# Records assets/demo.gif from real tickerflow commands.
# Record it locally: vhs demo.tape (needs tickerflow[serve] installed).
# The Demo workflow runs it on GitHub, where Binance answers HTTP 451,
# so the GIF it uploads shows that error above the crypto tables.

Output assets/demo.gif

Set Shell "bash"
Set Theme "Dracula"
Set FontFamily "JetBrains Mono"
Set FontSize 14
Set Width 1200
Set Height 700
Set Padding 20

Type "tickerflow fetch BTCUSDT 4h 5"
Enter
Wait@30s
Sleep 2.5s

Type "tickerflow fetch AAPL 15m 5"
Enter
Wait@30s
Sleep 2.5s

Type "tickerflow fetch ETHUSDT 1m 5"
Enter
Wait@30s
Sleep 2.5s

Ctrl+L
Type "tickerflow chart BTCUSDT 15m 30"
Enter
Wait@30s
Sleep 4s

Ctrl+L
Type "tickerflow serve --port 8000 &> /dev/null &"
Enter
Sleep 5s

Type "curl -s localhost:8000/providers/BTCUSDT; echo"
Enter
Wait@30s
Sleep 2s

Type "curl -s 'localhost:8000/ohlcv/BTCUSDT?interval=1h&limit=2' | python -m json.tool"
Enter
Wait@30s
Sleep 4s

