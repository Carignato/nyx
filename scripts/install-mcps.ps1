# Optional: connects Obscura to Claude Code typed by hand (terminal).
# The voice assistant does not need this: it has its own tools.
$obscura = Join-Path $env:LOCALAPPDATA 'Programs\obscura\obscura.exe'
claude mcp add --scope user obscura -- $obscura mcp --obey-robots
claude mcp list
