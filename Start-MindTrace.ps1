$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$mindtracePython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $mindtracePython)) {
    py -3.11 -m venv .venv
    if ($LASTEXITCODE) { throw '请安装 Python 3.11 后重试。' }
    & $mindtracePython -m pip install -r requirements.txt
    if ($LASTEXITCODE) { throw 'MindTrace 依赖安装失败。' }
}
& $mindtracePython -m mindtrace.server --open
