# Cài bộ công cụ kho tri thức cho người dùng Windows đang đăng nhập. Chạy bằng "Cài đặt.bat", chạy lại lúc nào cũng được.
# Cùng cách làm với "Cài đặt.command" của macOS: chuẩn bị xong trong ~\.kb\.dang-cai rồi mới đổi vào chỗ thật,
# có nhật ký để trả lại bản cũ nếu lỗi giữa chừng. Viết cho Windows PowerShell 5.1.
#
# Lưu ý khi sửa: PowerShell coi dấu “ ” như dấu " nên chuỗi có “ ” phải đặt trong nháy đơn.

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.Windows.Forms

$Title = 'Cài đặt AskDocs'
$UserHome = $env:USERPROFILE
$Root = Join-Path $UserHome '.kb'
$Manifest = Join-Path $Root 'manifest.txt'
$Stage = Join-Path $Root '.dang-cai'
$New = Join-Path $Stage 'moi'
$Old = Join-Path $Stage 'cu'
$Journal = Join-Path $Stage 'nhat-ky'
$Backup = Join-Path $Root ('backup\' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
$Kit = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$Launcher = 'Tạo kho mới.bat'
$Remover = 'Gỡ cài đặt.bat'
$Log = Join-Path ([IO.Path]::GetTempPath()) ('cai-dat-kho-tri-thuc-' + $PID + '.log')
$Nl = "`r`n"
$Utf8 = New-Object Text.UTF8Encoding($false)
$script:Todo = @()       # việc người dùng còn phải tự làm, hiện ở cuối
$script:Notes = @()      # điều cần cho người dùng biết, hiện ở cuối
$script:Items = @()      # @{ Src; Dest }: thứ sẽ đổi vào chỗ thật; Src rỗng là chỉ cất bản đang có đi
$script:OldPaths = @()   # đường dẫn mà lần cài trước đã tạo
$script:Owned = $false   # tiến trình này đang giữ $Stage

# ---------- nói chuyện với người dùng ----------

function Show-Dialog([string]$Text, [string]$Buttons = 'OK') {
    if ($env:KB_AUTO) { return $Buttons -eq 'OK' }   # chạy từ nút Cập nhật trong Obsidian: câu hỏi nào cũng coi như không đồng ý
    $owner = New-Object Windows.Forms.Form -Property @{ TopMost = $true }
    $answer = [Windows.Forms.MessageBox]::Show($owner, $Text, $Title, $Buttons)
    $owner.Dispose()
    return "$answer" -in 'OK', 'Yes'
}

function Add-Note([string]$Text) { Write-Host "  * $Text"; $script:Notes += $Text }
function Add-Todo([string]$Text) { Write-Host "  ! $Text"; $script:Todo += $Text }
function Stop-Install([string]$Text) { throw $Text }
function Stop-WithLog([string]$Text) {
    $script:KeepLog = $true
    throw ($Text + $Nl + $Nl + 'Chi tiết kỹ thuật để gửi người hỗ trợ: ' + $Log)
}

# ---------- tìm và chạy lệnh ----------

# PATH mới nhất trong registry (winget vừa cài xong thì cửa sổ này chưa thấy), cộng các chỗ hay gặp
function Update-SearchPath {
    $dirs = @($env:PATH -split ';')
    $dirs += [Environment]::GetEnvironmentVariable('Path', 'User') -split ';'
    $dirs += [Environment]::GetEnvironmentVariable('Path', 'Machine') -split ';'
    $dirs += "$UserHome\.local\bin", "$env:APPDATA\npm", "$env:LOCALAPPDATA\Microsoft\WinGet\Links",
             "$env:ProgramFiles\nodejs", "$UserHome\.volta\bin"
    # Bỏ WindowsApps: lệnh ở đó có thể chỉ là lối tắt mở ứng dụng hoặc Microsoft Store
    $script:Search = @($dirs | ForEach-Object { [Environment]::ExpandEnvironmentVariables("$_").Trim().Trim('"').TrimEnd('\') } |
        Where-Object { $_ -match '^[A-Za-z]:\\' -and $_ -notlike '*\WindowsApps' } | Select-Object -Unique)
}

function Find-All([string]$Name) {
    foreach ($d in $script:Search) {
        foreach ($ext in '.exe', '.cmd') {
            $f = $d + '\' + $Name + $ext
            if ([IO.File]::Exists($f)) { $f }
        }
    }
}

function Find-Command([string]$Name) { return [string](Find-All $Name | Select-Object -First 1) }

function Get-ToolVersion([string]$Exe) {
    $ErrorActionPreference = 'Continue'   # PowerShell 5.1 coi mọi dòng stderr là lỗi
    $text = (& $Exe --version 2>$null | Out-String)
    if ($text -match '\d+\.\d+\.\d+') { return $Matches[0] }
    return ''
}

function Test-AtLeast([string]$Have, [string]$Need) { return ($Have -ne '') -and ([version]$Have -ge [version]$Need) }

# Chạy lệnh, ghi mọi thứ nó in ra vào $Log; trả về $true khi lệnh thành công
function Invoke-Logged([string]$Exe, [string[]]$Arguments) {
    $ErrorActionPreference = 'Continue'
    $global:LASTEXITCODE = 1
    & $Exe @Arguments 2>&1 | ForEach-Object { "$_" } | Out-File -LiteralPath $Log -Append -Encoding utf8
    return ($LASTEXITCODE -eq 0)
}

function Find-Node {
    foreach ($n in (Find-All 'node')) {
        if (Test-AtLeast (Get-ToolVersion $n) "$($V.NODE_MIN).0.0") { return $n }
    }
    return ''
}

function Test-Obsidian {
    foreach ($k in 'HKCU:\Software\Classes\obsidian', 'HKLM:\Software\Classes\obsidian') { if (Test-Path $k) { return $true } }
    foreach ($d in "$env:LOCALAPPDATA\Programs\Obsidian", "$env:LOCALAPPDATA\Obsidian", "$env:ProgramFiles\Obsidian") {
        if ([IO.File]::Exists("$d\Obsidian.exe")) { return $true }
    }
    return $false
}

# ---------- phần mềm cần có ----------

function Install-WithWinget([string]$Id, [string]$Name, [string]$Url) {
    $winget = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $winget) { Stop-Install "Máy không có winget nên bộ cài không tự cài được $Name. Hãy cài $Name từ $Url rồi chạy lại." }
    Write-Host "  Đang cài $Name..."
    # Không xét mã thoát: winget báo khác 0 cả khi phần mềm đã có sẵn. Nơi gọi tự tìm lại lệnh.
    [void](Invoke-Logged $winget.Source @('install', '--id', $Id, '-e', '--source', 'winget', '--accept-source-agreements', '--accept-package-agreements'))
    Update-SearchPath
}

function Get-Uv {
    $uv = Find-Command 'uv'
    if (-not $uv) {
        $ok = Show-Dialog ('Máy chưa có uv, chương trình miễn phí dùng để chuyển tài liệu của bạn sang dạng wiki.' + $Nl + $Nl +
            'Cài uv bằng winget của Windows? Chọn Yes nghĩa là bạn đồng ý với điều khoản của winget và của uv.') 'YesNo'
        if (-not $ok) { Stop-Install 'Bộ công cụ không chạy được khi thiếu uv. Khi nào sẵn sàng, bạn chạy lại “Cài đặt”.' }
        Install-WithWinget 'astral-sh.uv' 'uv' 'docs.astral.sh/uv'
        $uv = Find-Command 'uv'
        if (-not $uv) { Stop-WithLog 'Không cài được uv. Kiểm tra mạng rồi thử lại.' }
    }
    Write-Host "  Có uv: $uv"
    return $uv
}

# Trả về chuỗi rỗng khi người dùng không đồng ý cài
function Get-Node {
    $node = Find-Node
    if (-not $node) {
        $ok = Show-Dialog ("Khung chat cần Node.js từ bản $($V.NODE_MIN), máy này chưa có hoặc đang có bản cũ hơn." + $Nl + $Nl +
            'Cài Node.js bằng winget của Windows? Windows có thể hỏi quyền quản trị. Chọn Yes nghĩa là bạn đồng ý với điều khoản của winget và của Node.js.') 'YesNo'
        if (-not $ok) { return '' }
        Install-WithWinget 'OpenJS.NodeJS.LTS' 'Node.js' 'nodejs.org'
        $node = Find-Node
        if (-not $node) { Stop-WithLog "Không cài được Node.js từ bản $($V.NODE_MIN). Kiểm tra mạng rồi thử lại." }
    }
    Write-Host "  Có Node.js: $node"
    return $node
}

# ---------- chuẩn bị bản mới trong $New ----------

function Test-Exists([string]$Path) { return [IO.File]::Exists($Path) -or [IO.Directory]::Exists($Path) }

# Xoá cả thư mục có đường dẫn dài hơn 260 ký tự (hay gặp trong node_modules)
function Remove-Tree([string]$Path) {
    if ([IO.File]::Exists($Path)) { [IO.File]::Delete($Path); return }
    if (-not [IO.Directory]::Exists($Path)) { return }
    Remove-Item -LiteralPath $Path -Recurse -Force -ErrorAction SilentlyContinue
    if ([IO.Directory]::Exists($Path)) { & cmd.exe /d /c rd /s /q "\\?\$Path" }
    if ([IO.Directory]::Exists($Path)) { throw "Không xoá được $Path" }
}

function Move-Any([string]$From, [string]$To) {
    if ([IO.Directory]::Exists($From)) { [IO.Directory]::Move($From, $To) } else { [IO.File]::Move($From, $To) }
}

function Add-Swap([string]$Src, [string]$Dest) { $script:Items += @{ Src = $Src; Dest = $Dest } }

function Add-Copy([string]$From, [string]$Name, [string]$Dest) {
    $to = Join-Path $New $Name
    Copy-Item -LiteralPath $From -Destination $to -Recurse -Force
    # Bỏ dấu "tải từ mạng" của Windows
    if ([IO.Directory]::Exists($to)) { Get-ChildItem -LiteralPath $to -Recurse -Force -File | Unblock-File } else { Unblock-File -LiteralPath $to }
    Add-Swap $to $Dest
}

# Cầu nối giữa khung chat và agent, cài riêng trong ~\.kb\acp
function Add-Adapter([string]$Id, [string]$Name, [string]$Version, [string]$Mode) {
    $want = "@agentclientprotocol/$Name@$Version $Mode"
    $cur = Join-Path $Root "acp\$Id"
    $mark = Join-Path $cur 'kieu-cai.txt'
    if (($script:OldPaths -contains $cur) -and [IO.File]::Exists($mark) -and ([IO.File]::ReadAllText($mark).Trim() -eq $want) -and
        [IO.File]::Exists("$cur\node_modules\.bin\$Name.cmd")) {
        Write-Host "  Phần kết nối $Name đã đúng phiên bản, không cài lại."
        return
    }
    $npm = Join-Path (Split-Path -Parent $Node) 'npm.cmd'
    if (-not [IO.File]::Exists($npm)) { $npm = Find-Command 'npm' }
    if (-not $npm) { Stop-Install 'Máy có Node.js nhưng thiếu npm. Hãy cài lại Node.js từ nodejs.org.' }
    $opt = '--include=optional'
    if ($Mode -eq 'light') { $opt = '--omit=optional' }
    Write-Host "  Đang tải phần kết nối $Name, có thể mất vài phút..."
    $dir = Join-Path $New "acp\$Id"
    [void][IO.Directory]::CreateDirectory($dir)
    [IO.File]::WriteAllText("$dir\package.json", '{"private":true}', $Utf8)
    $ok = Invoke-Logged $npm @('install', '--prefix', $dir, $opt, '--save-exact', '--no-audit', '--no-fund', "@agentclientprotocol/$Name@$Version")
    # Chạy thử --version để chắc bản vừa tải khởi động được, trước khi đụng tới bản cũ
    if ($ok) { $ok = Invoke-Logged "$dir\node_modules\.bin\$Name.cmd" @('--version') }
    if (-not $ok) { Stop-WithLog "Không tải được phần kết nối $Name. Kiểm tra mạng rồi thử lại." }
    [IO.File]::WriteAllText("$dir\kieu-cai.txt", $want, $Utf8)
    Add-Swap $dir $cur
}

function New-Preset([string]$Command, [object[]]$Arguments, [object[]]$Variables) {
    if (-not $Command) { return [ordered]@{ enabled = $false } }
    return [ordered]@{ command = $Command; args = @($Arguments); env = @($Variables); enabled = $true }
}

function Write-AgentsJson {
    $claudeCmd = ''; $claudeEnv = @(); $codexCmd = ''; $default = 'antigravity-cli'
    if ($Codex) { $codexCmd = "$Root\acp\codex-acp\node_modules\.bin\codex-acp.cmd"; $default = 'codex-acp' }
    if ($Claude) {
        $claudeCmd = "$Root\acp\claude-code-acp\node_modules\.bin\claude-agent-acp.cmd"; $default = 'claude-code-acp'
        if ($ClaudeMode -eq 'light') { $claudeEnv = @([ordered]@{ key = 'CLAUDE_CODE_EXECUTABLE'; value = $Claude }) }
    }
    $config = [ordered]@{
        nodePath       = "$Node"
        defaultAgentId = $default
        presetAgents   = [ordered]@{
            'claude-code-acp' = New-Preset $claudeCmd @() $claudeEnv
            'codex-acp'       = New-Preset $codexCmd @() @([ordered]@{ key = 'INITIAL_AGENT_MODE'; value = 'workspace-write' })
            'antigravity-cli' = New-Preset $Agy @('acp') @()
        }
    }
    [IO.File]::WriteAllText("$New\agents.json", (ConvertTo-Json $config -Depth 6), $Utf8)
    Add-Swap "$New\agents.json" "$Root\agents.json"
}

function Write-Manifest {
    $paths = @($script:Items | Where-Object { $_.Src } | ForEach-Object { $_.Dest }) + $Manifest
    $paths += @($script:OldPaths | Where-Object { Test-Exists $_ })   # phần cũ mà lần này không đụng tới vẫn là của mình
    $lines = @('# Bộ cài ghi file này. "Gỡ cài đặt" chỉ xoá những dòng path= dưới đây.', "version=$($V.KIT)", "uv=$Uv")
    $lines += $paths | Select-Object -Unique | ForEach-Object { "path=$_" }
    [IO.File]::WriteAllText("$New\manifest.txt", (($lines -join $Nl) + $Nl), $Utf8)
    Add-Swap "$New\manifest.txt" $Manifest
}

function Start-Stage {
    if ([IO.Directory]::Exists($Stage)) {
        $other = 0
        if ([IO.File]::Exists("$Stage\pid")) { [void][int]::TryParse([IO.File]::ReadAllText("$Stage\pid"), [ref]$other) }
        $running = $other -and (Get-Process -Id $other -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -eq 'powershell' })
        if ($running) { Stop-Install 'Một cửa sổ cài đặt khác đang chạy. Hãy chờ cửa sổ đó xong.' }
        Write-Host '  Lần cài trước bị ngắt giữa chừng, đang khôi phục...'
        Undo-Install
    }
    [void][IO.Directory]::CreateDirectory($New)
    [void][IO.Directory]::CreateDirectory($Old)
    [IO.File]::WriteAllText("$Stage\pid", "$PID")
    $script:Owned = $true
}

# ---------- đổi bản mới vào chỗ thật ----------

function Get-KeepAside([string]$Path) {
    $name = $Path
    if ($name.StartsWith("$UserHome\")) { $name = $name.Substring($UserHome.Length + 1) }
    return Join-Path $Backup ($name.TrimStart('.') -replace '[\\:]', '_')
}

function Install-Items {
    for ($i = 0; $i -lt $script:Items.Count; $i++) {
        $src = $script:Items[$i].Src; $dest = $script:Items[$i].Dest; $bak = ''
        if (Test-Exists $dest) {
            if ($script:OldPaths -contains $dest) { $bak = Join-Path $Old "$i" }
            else {
                $bak = Get-KeepAside $dest
                [void][IO.Directory]::CreateDirectory($Backup)
                Add-Note ('Đã có sẵn “{0}” không do bộ cài này tạo. Bản đó được cất ở “{1}”, không bị xoá.' -f $dest, $bak)
            }
        }
        [IO.File]::AppendAllText($Journal, "$dest`t$bak$Nl", $Utf8)
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $dest))
        if ($bak) { Move-Any $dest $bak }
        if ($src) { Move-Any $src $dest }
    }
    [IO.File]::Delete($Journal)   # từ đây bản mới là bản chính thức
}

# Trả lại bản cũ theo nhật ký, đi từ dòng cuối lên, rồi dọn $Stage
function Undo-Install {
    if ([IO.File]::Exists($Journal)) {
        $lines = @([IO.File]::ReadAllLines($Journal) | Where-Object { $_ })
        [array]::Reverse($lines)
        foreach ($line in $lines) {
            $dest, $bak = $line -split "`t", 2
            if (-not $bak) { Remove-Tree $dest }
            elseif (Test-Exists $bak) { Remove-Tree $dest; Move-Any $bak $dest }
        }
        [IO.File]::Delete($Journal)
    }
    Remove-Tree $Stage
    foreach ($d in $Backup, "$Root\backup", "$Root\acp", $Root) {
        if ([IO.Directory]::Exists($d) -and -not (Get-ChildItem -LiteralPath $d -Force | Select-Object -First 1)) { [IO.Directory]::Delete($d) }
    }
}

# Bản trên Desktop chỉ là lối tắt: không ghi được thì vẫn coi là cài xong. Trả về câu chỉ chỗ.
function Add-DesktopLauncher {
    $fallback = "trong thư mục $Root"
    try {
        $desktop = [Environment]::GetFolderPath('Desktop')   # đúng cả khi OneDrive đã chuyển Desktop đi
        if (-not $desktop) { return $fallback }
        $dest = Join-Path $desktop $Launcher
        if ((Test-Exists $dest) -and ($script:OldPaths -notcontains $dest)) {
            $bak = Get-KeepAside $dest
            [void][IO.Directory]::CreateDirectory($Backup)
            Move-Any $dest $bak
            Add-Note ('Trên Desktop đã có file khác tên “{0}”. File đó được cất ở “{1}”.' -f $Launcher, $bak)
        }
        Copy-Item -LiteralPath (Join-Path $Root $Launcher) -Destination $dest -Force
        if ([IO.File]::ReadAllLines($Manifest) -notcontains "path=$dest") { [IO.File]::AppendAllText($Manifest, "path=$dest$Nl", $Utf8) }
        return 'trên Desktop (màn hình nền)'
    } catch {
        Add-Note ('Không ghi được vào Desktop, nên “Tạo kho mới” chỉ nằm trong thư mục {0}.' -f $Root)
        return $fallback
    }
}

# ---------- chạy ----------

$code = 1
try {
    foreach ($f in 'installer\versions.txt', "installer\windows\$Launcher", "installer\$Remover", 'installer\windows\tao-kho-moi.ps1',
                   'installer\windows\go-cai-dat.ps1', 'scripts\kb.py', 'template\AGENTS.md', 'template\.obsidian\plugins\agent-client\main.js',
                   'vendor\llm-wiki-lint\llm-wiki', 'skills\kb-ingest\SKILL.md') {
        if (-not [IO.File]::Exists((Join-Path $Kit $f))) { Stop-Install "Bộ cài thiếu file $f. Hãy tải lại trọn bộ và giải nén hết trước khi chạy." }
    }
    $V = @{}
    foreach ($line in [IO.File]::ReadAllLines("$Kit\installer\versions.txt")) {
        if ($line -match '^([A-Z_]+)=(.+)$') { $V[$Matches[1]] = $Matches[2].Trim() }
    }
    $oldVersion = ''
    if ([IO.File]::Exists($Manifest)) {
        foreach ($line in [IO.File]::ReadAllLines($Manifest)) {
            if ($line.StartsWith('path=')) { $script:OldPaths += $line.Substring(5) }
            if ($line.StartsWith('version=')) { $oldVersion = ' (trên máy đang có bản ' + $line.Substring(8) + ')' }
        }
    }
    Write-Host "AskDocs, bản $($V.KIT)$oldVersion"

    Write-Host "$($Nl)1/3 Kiểm tra máy"
    Update-SearchPath
    $Claude = Find-Command 'claude'; $Codex = Find-Command 'codex'; $Agy = Find-Command 'agy'
    if ($Claude) { Write-Host "  Có Claude Code: $Claude" }
    if ($Codex) { Write-Host "  Có Codex: $Codex" }
    if ($Agy) { Write-Host "  Có Antigravity: $Agy" }
    if (-not ($Claude -or $Codex -or $Agy)) {
        Stop-Install ('Máy chưa có trợ lý AI nào mà bộ công cụ dùng được. Hãy cài và đăng nhập một trong ba, rồi chạy lại “Cài đặt”:' + $Nl +
            '• Claude Code: claude.com/claude-code' + $Nl +
            '• Codex: developers.openai.com/codex/cli' + $Nl +
            '• Antigravity CLI (lệnh agy, riêng với ứng dụng Antigravity): antigravity.google/docs/getting-started?tab=cli')
    }
    if ($Agy -and -not (Test-AtLeast (Get-ToolVersion $Agy) $V.AGY_MIN)) {
        Add-Todo "Cập nhật Antigravity CLI lên bản từ $($V.AGY_MIN), nếu không khung chat có thể không chạy với Antigravity."
    }
    if ($Claude -and -not (Test-AtLeast (Get-ToolVersion $Claude) $V.CLAUDE_NEW)) {
        Add-Todo 'Cập nhật Claude Code để khung chat có các model mới nhất: mở Terminal, chạy “claude update”.'
    }
    $Uv = Get-Uv
    $Node = ''
    if ($Claude -or $Codex) {
        $Node = Get-Node
        if (-not $Node) {
            if (-not $Agy) { Stop-Install 'Khung chat không chạy được với Claude Code hoặc Codex khi thiếu Node.js.' }
            $Claude = ''; $Codex = ''
            Add-Note 'Chưa có Node.js nên chỉ cài cho Antigravity. Muốn dùng Claude Code hoặc Codex thì chạy lại “Cài đặt” và đồng ý cài Node.js.'
        }
    }
    if ($Node) { $env:PATH = (Split-Path -Parent $Node) + ';' + $env:PATH }
    if (-not (Test-Obsidian)) { Add-Todo 'Cài Obsidian từ obsidian.md/download. Bạn sẽ xem kho và hỏi đáp trong ứng dụng này.' }

    Write-Host "$($Nl)2/3 Chuẩn bị"
    Start-Stage
    Add-Copy "$Kit\scripts\kb.py" 'kb.py' "$Root\kb.py"
    Add-Copy "$Kit\template" 'template' "$Root\template"
    Add-Copy "$Kit\vendor\llm-wiki-lint" 'llm-wiki-lint' "$Root\llm-wiki-lint"
    Add-Copy "$Kit\installer\windows\tao-kho-moi.ps1" 'tao-kho-moi.ps1' "$Root\tao-kho-moi.ps1"
    Add-Copy "$Kit\installer\windows\go-cai-dat.ps1" 'go-cai-dat.ps1' "$Root\go-cai-dat.ps1"
    Add-Copy "$Kit\installer\windows\$Launcher" $Launcher "$Root\$Launcher"
    Add-Copy "$Kit\installer\$Remover" $Remover "$Root\$Remover"
    $ClaudeMode = 'light'
    if ($Claude) {
        if (-not (Test-AtLeast (Get-ToolVersion $Claude) $V.CLAUDE_MIN)) {
            $ClaudeMode = 'full'
            Add-Note ('Claude Code trên máy cũ hơn bản {0} nên bộ cài tải kèm một bản riêng (khoảng 420 MB). Muốn gọn hơn: cập nhật Claude Code rồi chạy lại “Cài đặt”.' -f $V.CLAUDE_MIN)
        }
        Add-Adapter 'claude-code-acp' 'claude-agent-acp' $V.CLAUDE_ACP $ClaudeMode
        Add-Copy "$Kit\skills\kb-ingest" 'skill-claude' "$UserHome\.claude\skills\kb-ingest"
    }
    if ($Codex) {
        Add-Adapter 'codex-acp' 'codex-acp' $V.CODEX_ACP 'full'
        # Codex gặp hai skill trùng tên thì không nạp bản nào, nên cất bản ở chỗ cũ đi
        if (Test-Exists "$UserHome\.codex\skills\kb-ingest") { Add-Swap '' "$UserHome\.codex\skills\kb-ingest" }
    }
    if ($Codex -or $Agy) { Add-Copy "$Kit\skills\kb-ingest" 'skill-agents' "$UserHome\.agents\skills\kb-ingest" }
    Write-AgentsJson
    Write-Host '  Đang chuẩn bị bộ chuyển tài liệu, lần đầu có thể mất vài phút...'
    if (-not (Invoke-Logged $Uv @('run', '--script', "$New\kb.py", '--help'))) { Stop-WithLog 'Bộ chuyển tài liệu không chạy được. Kiểm tra mạng rồi thử lại.' }
    Write-Manifest

    Write-Host "$($Nl)3/3 Cài vào máy"
    try { Install-Items } catch {
        "$_" | Out-File -LiteralPath $Log -Append -Encoding utf8
        Stop-WithLog 'Không ghi được vào máy. Nếu Obsidian đang mở, hãy đóng lại rồi thử lại.'
    }
    $where = Add-DesktopLauncher
    # uv nhớ môi trường theo đường dẫn script: chạy một lần ở chỗ thật để lần tạo kho đầu tiên không phải chờ
    [void](Invoke-Logged $Uv @('run', '--script', "$Root\kb.py", '--help'))

    $names = @(); if ($Claude) { $names += 'Claude Code' }; if ($Codex) { $names += 'Codex' }; if ($Agy) { $names += 'Antigravity' }
    $text = "Đã cài xong AskDocs $($V.KIT) cho $($names -join ', ')." + $Nl + $Nl + ('Bước tiếp theo: bấm đúp “Tạo kho mới” {0}.' -f $where)
    if ($script:Todo) { $text += $Nl + $Nl + 'Việc bạn còn phải làm:' + $Nl + '• ' + ($script:Todo -join "$Nl• ") }
    if ($script:Notes) { $text += $Nl + $Nl + 'Lưu ý:' + $Nl + '• ' + ($script:Notes -join "$Nl• ") }
    Write-Host "$($Nl)ĐÃ CÀI XONG."
    $code = 0
} catch {
    $kept = 'Máy chưa bị thay đổi gì trong thư mục .kb.'
    if ([IO.File]::Exists($Manifest)) { $kept = 'Bản đã cài trước đó vẫn dùng bình thường.' }
    $text = 'Chưa cài được.' + $Nl + $Nl + $_.Exception.Message + $Nl + $Nl + $kept
    Write-Host "$($Nl)CHƯA CÀI ĐƯỢC: $($_.Exception.Message)"
} finally {
    if ($script:Owned) {
        try { Undo-Install } catch {
            if ([IO.File]::Exists($Journal)) { Write-Host "Không trả lại được hết bản cũ. Hãy gửi thư mục $Stage cho người hỗ trợ, đừng xoá." }
        }
    }
    if (-not $script:KeepLog) { Remove-Item -LiteralPath $Log -Force -ErrorAction SilentlyContinue }
}
[void](Show-Dialog $text)
exit $code
