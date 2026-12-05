# Optional: connects Obscura and Firecrawl to Claude Code typed by hand (terminal).
# The voice assistant does not need this: it has its own tools.
$obscura = Join-Path $env:LOCALAPPDATA 'Programs\obscura\obscura.exe'
claude mcp add --scope user obscura -- $obscura mcp --obey-robots
claude mcp add --scope user firecrawl --env FIRECRAWL_API_URL=http://127.0.0.1:3002 -- cmd /c npx -y firecrawl-mcp@3.40.0
claude mcp list
