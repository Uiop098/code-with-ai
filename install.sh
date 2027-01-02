#!/bin/bash
set -e

echo "Setting up 'cwai' universal command..."
chmod +x "$(pwd)/code_with_ai.py"

BIN_DIR="${PREFIX:-/usr}/bin"
if [ ! -w "$BIN_DIR" ]; then
    BIN_DIR="$HOME/.local/bin"
    mkdir -p "$BIN_DIR"
fi

ln -sf "$(pwd)/code_with_ai.py" "$BIN_DIR/cwai"

echo "Done! Installed 'cwai' to $BIN_DIR/cwai."
case ":$PATH:" in
    *":$BIN_DIR:"*)
        echo "You can now run 'cwai' (or 'cwai --tui') from any folder."
        ;;
    *)
        echo "Note: $BIN_DIR is not in your current shell's PATH yet."
        echo "Run: export PATH=\"$BIN_DIR:\$PATH\"  (or open a new terminal / run: source ~/.profile)"
        ;;
esac
