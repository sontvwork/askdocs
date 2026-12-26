# Gỡ bộ công cụ kho tri thức. Chỉ xoá những gì ~\.kb\manifest.txt ghi là do bộ cài tạo ra.
# Không đụng tới các kho, uv, Node.js, Obsidian hay trợ lý AI. Chạy bằng "Gỡ cài đặt.bat".

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms

$Title = 'Gỡ cài đặt kho tri thức'
$UserHome = $env:USERPROFILE
$Root = Join-Path $UserHome '.kb'
$Manifest = Join-Path $Root 'manifest.txt'
$Nl = "`r`n"

function Show-Dialog([string]$Text, [string]$Buttons = 'OK') {
    $owner = New-Object Windows.Forms.Form -Property @{ TopMost = $true }
    # Button2: bấm Enter thì là "No", không phải gỡ luôn
    $default = 'Button1'; if ($Buttons -eq 'YesNo') { $default = 'Button2' }
    $answer = [Windows.Forms.MessageBox]::Show($owner, $Text, $Title, $Buttons, 'None', $default)
    $owner.Dispose()
    return "$answer" -in 'OK', 'Yes'
}

function Remove-Tree([string]$Path) {
    if ([IO.File]::Exists($Path)) { [IO.File]::Delete($Path); return }
    if (-not [IO.Directory]::Exists($Path)) { return }
    Remove-Item -LiteralPath $Path -Recurse -Force -ErrorAction SilentlyContinue
    if ([IO.Directory]::Exists($Path)) { & cmd.exe /d /c rd /s /q "\\?\$Path" }   # đường dẫn dài hơn 260 ký tự
    if ([IO.Directory]::Exists($Path)) { throw "Không xoá được $Path" }
}

if (-not [IO.File]::Exists($Manifest)) {
    [void](Show-Dialog 'Không thấy bản cài nào trên máy này, nên không có gì để gỡ.')
    exit 0
}
$ok = Show-Dialog ('Gỡ bộ công cụ kho tri thức khỏi máy này?' + $Nl + $Nl +
    'Sẽ xoá: công cụ trong thư mục .kb, skill kb-ingest và nút “Tạo kho mới”.' + $Nl + $Nl +
    'Giữ nguyên: mọi kho và tài liệu của bạn, Obsidian, uv, Node.js và các trợ lý AI. Bạn vẫn đọc được kho bằng Obsidian, nhưng khung chat trong kho sẽ ngừng chạy cho tới khi cài lại.') 'YesNo'
if (-not $ok) { exit 0 }

# Chỉ nhận đúng các chỗ mà bộ cài có thể ghi, phòng khi manifest bị sửa hoặc hỏng
$allowed = @('kb.py', 'template', 'llm-wiki-lint', 'agents.json', 'acp\claude-code-acp', 'acp\codex-acp', 'tao-kho-moi.ps1',
    'go-cai-dat.ps1', 'Tạo kho mới.bat', 'Gỡ cài đặt.bat') | ForEach-Object { "$Root\$_" }
$allowed += "$UserHome\.claude\skills\kb-ingest", "$UserHome\.agents\skills\kb-ingest"
$allowed += Join-Path ([Environment]::GetFolderPath('Desktop')) 'Tạo kho mới.bat'

$left = @()
foreach ($line in [IO.File]::ReadAllLines($Manifest)) {
    if (-not $line.StartsWith('path=')) { continue }
    $p = $line.Substring(5)
    if ($p -eq $Manifest) { continue }
    if ($allowed -notcontains $p) { Write-Host "Bỏ qua dòng lạ trong danh sách: $p"; continue }
    try { Remove-Tree $p } catch { $left += $p }
}
if ($left) {   # giữ manifest để lần sau gỡ tiếp được
    [void](Show-Dialog ('Chưa xoá được hết. Hãy đóng Obsidian rồi chạy “Gỡ cài đặt” trong bộ cài lần nữa.' + $Nl + $Nl + 'Còn lại:' + $Nl + ($left -join $Nl)))
    exit 1
}
[IO.File]::Delete($Manifest)
$text = 'Đã gỡ xong. Các kho của bạn còn nguyên.'
try { Remove-Tree "$Root\.dang-cai" } catch { }   # phần còn sót nếu lần cài cuối bị ngắt
foreach ($d in "$Root\acp", $Root) {
    if ([IO.Directory]::Exists($d) -and -not (Get-ChildItem -LiteralPath $d -Force | Select-Object -First 1)) { [IO.Directory]::Delete($d) }
}
if ([IO.Directory]::Exists($Root)) {
    $text += "$Nl$($Nl)Thư mục $Root vẫn còn vì có file không do bộ cài tạo, hoặc file của bạn đã được cất trong $Root\backup."
}
[void](Show-Dialog $text)
exit 0
