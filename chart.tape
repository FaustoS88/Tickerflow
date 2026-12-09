# Records assets/chart.png, the picture in the README's Terminal Chart section.
# Locally: vhs chart.tape (needs tickerflow installed).

Set Shell "bash"
Set Theme "Dracula"
Set FontFamily "JetBrains Mono"
Set FontSize 14
Set Width 460
Set Height 520
Set Padding 20

Type "tickerflow chart BTCUSDT 15m 30"
Enter
Wait@30s
Sleep 2s
Screenshot assets/chart.png
