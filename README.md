# MT0ach Player 2.2

1. Download MT0ach-Player-2.2-portable.zip from the repository's Releases. Extract the entire MT0ach-Player folder and run MT0ach-Player.exe inside it. Keep the _internal folder beside the EXE.
2. Start the game in borderless windowed mode and start MT0ach Player.
3. Choose the game window and click Start streaming, then share the 12-character room code with your coach.
4. The coach goes to https://mt0ach.onrender.com and enters the code. Return to the game.
5. The coach draws with left mouse; right mouse clears all. Ctrl+Alt+F12 stops the player's session.

The player captures the visible foreground game client rectangle, uses low-latency H.264 where supported, with JPEG fallback; profiles target up to 60 frames/s at 540p or 720p, or 30 frames/s at 720p. The default profile is 720p60 with a 10 Mbps maximum. The bitrate cap is adjustable from 4 to 16 Mbps; capped CRF encoding prioritizes image quality and actual traffic varies with motion. Actual FPS depends on capture performance, connection and browser. It sends the stream using a TLS WebSocket. The backend relays frames to a single coach without storing them. Normalized drawing coordinates are sent separately to a click-through transparent native Windows window. Capture pauses when the selected game is no longer foreground. Visible overlapping desktop content in the game rectangle may be captured. Sound is not transmitted. The game must allow desktop capture and an external overlay; verify the game's rules before use. Exclusive fullscreen may produce a black image or prevent the overlay from displaying. No process injection.

The server requires Node.js and the two dependencies in package.json. Run npm install and npm start. Health endpoint: /health. To build Windows locally: install Python 3.12, websockets, Pillow, av, numpy, pyinstaller, then run python -m PyInstaller --onedir --noconsole --noupx --collect-all av --name MT0ach-Player overlay.py.
