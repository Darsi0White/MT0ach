# MT0ach Player 2.0

1. Download the Windows Player executable in the repository's Releases.
2. Start the game in borderless windowed mode and start MT0ach Player.
3. Choose the game window and click Start streaming, then share the 12-character room code with your coach.
4. The coach goes to https://mt0ach.onrender.com and enters the code. Return to the game.
5. The coach draws with left mouse; right mouse clears all. Ctrl+Alt+F12 stops the player's session.

The player captures the visible foreground game client rectangle, scales JPEG frames to at most 1280x720, and sends up to 12 frames/s using a TLS WebSocket. The backend relays frames to a single coach without storing them. Normalized drawing coordinates are sent separately to a click-through transparent native Windows window. Capture pauses when the selected game is no longer foreground. Visible overlapping desktop content in the game rectangle may be captured. Sound is not transmitted. The game must allow desktop capture and an external overlay; verify the game's rules before use. Exclusive fullscreen may produce a black image or prevent the overlay from displaying. No process injection.

The server requires Node.js and the two dependencies in package.json. Run npm install and npm start. Health endpoint: /health. To build Windows locally: install Python 3.12, websockets, Pillow, pyinstaller, then run python -m PyInstaller --onefile --noconsole --name MT0ach-Player overlay.py.
