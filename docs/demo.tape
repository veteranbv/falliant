# VHS tape for the Falliant demo GIF: vhs docs/demo.tape
# Requires the game runnable from ./venv/bin (see CONTRIBUTING.md)

Output docs/demo.gif

Set FontSize 15
Set Width 860
Set Height 560
Set Padding 12
Set Theme "Builtin Dark"

Hide
Type "export PATH=$PWD/venv/bin:$PATH && clear"
Enter
Sleep 500ms
Show

Type "falliant"
Sleep 500ms
Enter
Sleep 2s

# Start a Modern game and play
Enter
Sleep 1s

Left
Sleep 200ms
Left
Sleep 200ms
Up
Sleep 300ms
Space
Sleep 600ms

Right
Sleep 200ms
Right
Sleep 200ms
Type "z"
Sleep 300ms
Space
Sleep 600ms

Type "c"
Sleep 400ms
Left
Sleep 200ms
Up
Sleep 250ms
Space
Sleep 600ms

Right
Sleep 200ms
Up
Sleep 250ms
Down
Sleep 200ms
Down
Sleep 200ms
Space
Sleep 600ms

Left
Sleep 200ms
Left
Sleep 200ms
Left
Sleep 200ms
Space
Sleep 600ms

Type "c"
Sleep 400ms
Right
Sleep 250ms
Up
Sleep 250ms
Space
Sleep 700ms

Up
Sleep 250ms
Right
Sleep 200ms
Space
Sleep 600ms

Left
Sleep 200ms
Up
Sleep 250ms
Space
Sleep 900ms

Sleep 1.5s
