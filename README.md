# Gnome Clipboard History Manager

## Description
A robust clipboard history manager designed for the Gnome desktop environment using Python and PyGObject. This application monitors the system clipboard for text and image changes, maintains a persistent chronological history, and provides a convenient GTK3 interface to manage and restore clipboard items.

## Features
-   **Comprehensive Monitoring**: Automatically captures both text and image content from the system clipboard.
-   **Visual Interface**: A scrollable GTK3 window (TreeView) displaying history with visual previews for images.
-   **Quick Access**: "Always on top" window that allows users to quickly select items to paste back into the focused application.
-   **History Management**: Support for deleting individual items or purging the entire history list.
-   **Persistence**: Automatically saves history to a local file on exit and restores it upon application launch.
-   **User Friendly**: Movable window with a clean, native Gnome look and feel.

## Installation
1.  Clone the repository to your local machine.
2.  Ensure you have the required system libraries installed. On Debian/Ubuntu-based systems, run:
    ```bash
    sudo apt-get install python3-gi python3-gi-cairo gir1.2-gtk-3.0
    ```
3.  Install the Python requirements:
    ```bash
    pip install -r requirements.txt
    ```

## Usage
Run the application by executing the main entry point script:
```bash
python3 main.py
```
Once running, the clipboard manager will sit in the background (or visible depending on configuration). Copy text or images in any application, and they will appear in the manager's list. Click an item in the list to restore it to the active clipboard.

## Project Structure
```
.
├── main.py
├── requirements.txt
├── src
│   ├── __init__.py
│   ├── app.py
│   ├── clipboard_monitor.py
│   ├── config.py
│   ├── history_manager.py
│   └── ui
│       └── main_window.py
└── test___init__.py
```

## Dependencies
-   Python 3.x
-   PyGObject (GTK3 bindings)
-   python3-gi
-   python3-gi-cairo
-   gir1.2-gtk-3.0

## License
MIT License