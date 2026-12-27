# Tạo một kho tri thức mới trong ~\KhoTriThuc rồi chỉ người dùng mở nó bằng Obsidian. Chạy bằng "Tạo kho mới.bat".
# Không sửa cấu hình của Obsidian: người dùng tự chọn thư mục và tự bấm Trust.

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$Title = 'Tạo kho mới'
$Root = Join-Path $env:USERPROFILE '.kb'
$Base = Join-Path $env:USERPROFILE 'KhoTriThuc'   # không đặt trong Documents hay Desktop, vì OneDrive có thể đồng bộ tài liệu khách hàng lên mạng
$Nl = "`r`n"

function Show-Message([string]$Text) {
    $owner = New-Object Windows.Forms.Form -Property @{ TopMost = $true }
    [void][Windows.Forms.MessageBox]::Show($owner, $Text, $Title)
    $owner.Dispose()
}

# Trả về $null khi bấm Huỷ
function Read-Name([string]$Prompt, [string]$Value) {
    $form = New-Object Windows.Forms.Form -Property @{
        Text = $Title; ClientSize = (New-Object Drawing.Size(460, 210)); StartPosition = 'CenterScreen'; TopMost = $true
        FormBorderStyle = 'FixedDialog'; MaximizeBox = $false; MinimizeBox = $false; Font = (New-Object Drawing.Font('Segoe UI', 9))
    }
    $label = New-Object Windows.Forms.Label -Property @{ Text = $Prompt; Location = (New-Object Drawing.Point(16, 14)); Size = (New-Object Drawing.Size(428, 108)) }
    $box = New-Object Windows.Forms.TextBox -Property @{ Text = $Value; Location = (New-Object Drawing.Point(16, 126)); Width = 428 }
    $ok = New-Object Windows.Forms.Button -Property @{ Text = 'Tạo kho'; DialogResult = 'OK'; Location = (New-Object Drawing.Point(254, 166)); Size = (New-Object Drawing.Size(92, 28)) }
    $cancel = New-Object Windows.Forms.Button -Property @{ Text = 'Huỷ'; DialogResult = 'Cancel'; Location = (New-Object Drawing.Point(352, 166)); Size = (New-Object Drawing.Size(92, 28)) }
    $form.Controls.AddRange(@($label, $box, $ok, $cancel))
    $form.AcceptButton = $ok; $form.CancelButton = $cancel; $form.ActiveControl = $box
    $answer = $form.ShowDialog()
    $name = $box.Text
    $form.Dispose()
    if ("$answer" -ne 'OK') { return $null }
    return $name
}

# Lý do tên không dùng được; chuỗi rỗng nếu dùng được
function Get-NameProblem([string]$Name) {
    if (-not $Name) { return 'Bạn chưa nhập tên.' }
    if ($Name.StartsWith('.')) { return 'Tên không được bắt đầu bằng dấu chấm, vì Obsidian ẩn các thư mục như vậy.' }
    if ($Name.EndsWith('.')) { return 'Tên không được kết thúc bằng dấu chấm.' }
    if ($Name -match '[\\/:*?"<>|\x00-\x1f]') { return 'Tên không được chứa các ký tự / \ : * ? " < > |' }
    if ($Name -match '^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$') { return 'Windows không cho đặt tên này. Hãy chọn tên khác.' }
    if ($Name.Length -gt 80) { return 'Tên dài quá 80 ký tự.' }
    if (Test-Path -LiteralPath (Join-Path $Base $Name)) { return ('Đã có kho tên “{0}”. Hãy chọn tên khác.' -f $Name) }
    return ''
}

try {
    $uv = ''
    if (Test-Path -LiteralPath "$Root\manifest.txt") {
        foreach ($line in [IO.File]::ReadAllLines("$Root\manifest.txt")) { if ($line.StartsWith('uv=')) { $uv = $line.Substring(3) } }
    }
    if (-not $uv -or -not (Test-Path -LiteralPath $uv)) {   # uv được cài lại ở chỗ khác
        $uv = [string](Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source)
    }
    if (-not $uv -or -not (Test-Path -LiteralPath "$Root\kb.py")) {
        throw 'Máy này chưa cài bộ công cụ kho tri thức, hoặc bản cài bị thiếu. Hãy bấm đúp “Cài đặt” trong bộ cài rồi thử lại.'
    }

    $first = 'Đặt tên cho kho, ví dụ: Dự án A' + $Nl + $Nl + 'Kho được tạo trong thư mục KhoTriThuc ở thư mục người dùng của bạn. Mỗi dự án nên có một kho riêng.'
    $prompt = $first; $name = ''
    while ($true) {
        $name = Read-Name $prompt $name
        if ($null -eq $name) { exit 0 }
        $name = $name.Trim()
        $problem = Get-NameProblem $name
        if (-not $problem) { break }
        $prompt = $problem + $Nl + $Nl + $first
    }

    $dest = Join-Path $Base $name
    Write-Host ('Đang tạo kho “{0}”...' -f $name)
    [void][IO.Directory]::CreateDirectory($Base)
    $ErrorActionPreference = 'Continue'   # PowerShell 5.1 coi mọi dòng stderr là lỗi
    $all = @(& $uv run --script "$Root\kb.py" init $dest 2>&1)
    $failed = $LASTEXITCODE -ne 0
    $ErrorActionPreference = 'Stop'
    $errors = @($all | Where-Object { $_ -is [Management.Automation.ErrorRecord] } | ForEach-Object { $_.Exception.Message })
    if ($failed) {
        # Vừa kiểm tra ở trên là chưa có, nên đây chỉ là phần tạo dở
        if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
        $why = @($errors | Where-Object { $_ -like 'kb: *' } | ForEach-Object { $_.Substring(4) })
        if (-not $why) { $why = @($errors | Select-Object -Last 3) }
        throw (('Chưa tạo được kho “{0}”.' -f $name) + $Nl + $Nl + ($why -join $Nl))
    }
    $extra = ''
    $report = (@($all | Where-Object { $_ -is [string] }) -join "`n") | ConvertFrom-Json
    foreach ($w in $report.warnings) { $extra += $Nl + $Nl + 'Lưu ý: ' + $w }

    Start-Process explorer.exe -ArgumentList ('/select,"' + $dest + '"')
    # Cửa sổ chọn thư mục của Obsidian không tự tới kho mới, nên chép sẵn đường dẫn để người dùng dán vào
    $copied = ''
    try { Set-Clipboard -Value $dest; $copied = ' Đường dẫn kho đã được chép sẵn, bạn chỉ cần bấm Ctrl+V.' } catch { }
    # Kho chưa từng mở thì obsidian://open?path= có thể báo "Vault not found", nên mở màn hình chọn kho
    $opened = 'Obsidian đang mở màn hình chọn kho.'
    try { Start-Process 'obsidian://choose-vault' } catch { $opened = 'Không mở được Obsidian. Hãy cài Obsidian từ obsidian.md/download rồi mở lên.' }
    Show-Message (('Đã tạo kho “{0}”.' -f $name) + $Nl + $Nl + $opened + ' Bạn làm tiếp bốn bước:' + $Nl + $Nl +
        '1. Ở dòng “Open folder as vault”, bấm Open.' + $Nl +
        '2. Khi cửa sổ chọn thư mục hiện ra, dán đường dẫn kho vào ô “Folder” ở cuối cửa sổ.' + $copied + $Nl +
        ('    Đường dẫn: {0}' -f $dest) + $Nl +
        '3. Bấm “Select Folder”.' + $Nl +
        '4. Khi Obsidian hỏi có tin tưởng kho này không, bấm “Trust”.' + $Nl + $Nl +
        'Bạn chỉ làm việc này một lần cho mỗi kho.' + $extra)
} catch {
    Show-Message $_.Exception.Message
    exit 1
}
