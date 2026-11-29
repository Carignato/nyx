# Opcional: liga o Obscura e o Firecrawl ao Claude Code digitado (terminal).
# O assistente de voz nao precisa disto: ele tem ferramentas proprias.
$obscura = Join-Path $env:LOCALAPPDATA 'Programs\obscura\obscura.exe'
claude mcp add --scope user obscura -- $obscura mcp --obey-robots
claude mcp add --scope user firecrawl --env FIRECRAWL_API_URL=http://127.0.0.1:3002 -- cmd /c npx -y firecrawl-mcp@3.40.0
claude mcp list
