$ErrorActionPreference = "Stop"

# Load .env into process (simple parser)
function Load-DotEnv($path) {
	if (Test-Path $path) {
		Get-Content $path | ForEach-Object {
			if ($_ -match '^(\s*#|\s*$)') { return }
			$pair = $_ -split '=', 2
			if ($pair.Length -eq 2) {
				$key = $pair[0].Trim()
				$value = $pair[1].Trim().Trim('"')
				[System.Environment]::SetEnvironmentVariable($key, $value)
			}
		}
	}
}

$envPath = Join-Path (Get-Location) ".env"
Load-DotEnv $envPath

# Create venv if missing
if (!(Test-Path ".venv")) {
	python -m venv .venv
}

# Activate venv
$activate = ".\.venv\Scripts\Activate.ps1"
. $activate

# Install deps
pip install --upgrade pip
pip install -r requirements.txt

# Run bot
python bot.py
