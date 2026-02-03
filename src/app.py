"""
src/app.py

This module contains the ClipboardApp class, which serves as the entry point
and lifecycle manager for the Gnome Clipboard History Manager.

It handles application initialization, startup routines (instantiating core
logic classes), and window activation.
"""

import logging
import os
import sys
import gi

# We need to specify the GTK version before importing it
gi.require_version('Gtk', '3.0')

from gi.repository import Gtk, Gdk, GLib, Gio

# Define DEFAULT_STORAGE_PATH fallback early to ensure it is always defined.
# This prevents UnboundLocalError or NameError if imports fail or partial imports occur.
data_home = os.environ.get('XDG_DATA_HOME', os.path.expanduser('~/.local/share'))
DEFAULT_STORAGE_PATH = os.path.join(data_home, 'gnome_clipboard_manager', 'history.json')

# Attempt to import local modules
try:
    from .config import Config, DEFAULT_APP_ID, logger as config_logger
    from .clipboard_monitor import ClipboardMonitor, logger as monitor_logger
    from .history_manager import HistoryManager, DEFAULT_STORAGE_PATH as ImportedStoragePath
    from .ui.main_window import MainWindow, logger as ui_logger
    
    # Update DEFAULT_STORAGE_PATH if the import was successful
    DEFAULT_STORAGE_PATH = ImportedStoragePath
    
except ImportError as e:
    # Fallback for running as a script directly
    # FIX: Verify if the file is being run as a standalone script before attempting fallback imports.
    # If not, raise the error immediately to ensure the correct package installation/execution context is enforced.
    if __name__ == '__main__':
        print(f"Warning: Could not import local modules relative to package: {e}", file=sys.stderr)
        try:
            from config import Config, DEFAULT_APP_ID, logger as config_logger
            from clipboard_monitor import ClipboardMonitor, logger as monitor_logger
            from history_manager import HistoryManager, DEFAULT_STORAGE_PATH as ImportedStoragePath
            from ui.main_window import MainWindow, logger as ui_logger
            
            # Update DEFAULT_STORAGE_PATH if the fallback import was successful
            DEFAULT_STORAGE_PATH = ImportedStoragePath
            
        except ImportError:
            print("Error: Critical dependencies missing. Ensure project structure is correct.", file=sys.stderr)
            # Raise ImportError instead of exiting to allow caller to handle failure
            raise ImportError("Critical dependencies missing. Ensure project structure is correct.")
    else:
        # If running as an imported module, re-raise the original error to avoid hiding context
        print(f"Error: Import failed. Ensure the application is installed correctly: {e}", file=sys.stderr)
        raise

# Configure the root logger
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

class ClipboardApp(Gtk.Application):
    """
    The main Application class inheriting from Gtk.Application.

    Responsibilities:
    - Initializing the application configuration.
    - Setting up the HistoryManager and ClipboardMonitor.
    - Managing the MainWindow lifecycle.
    """

    def __init__(self):
        """
        Initialize the ClipboardApp.

        Sets the application ID and flags. The application ID is crucial for
        uniqueness on the DBus session bus and for handling single instance
        behavior (primary instance).
        """
        # 1. Initialize Config first.
        # This allows Config to load/modify the application ID before it is
        # registered with the system via super().__init__.
        final_app_id = DEFAULT_APP_ID

        try:
            self.config = Config(
                app_id=DEFAULT_APP_ID,
                max_history=50,  # Default if not loaded
                refresh_rate=500 # Default ms if not loaded
            )

            # 2. Retrieve the final application ID from config
            # Ensure get_app_id returns a string, otherwise fall back.
            retrieved_app_id = self.config.get_app_id()
            
            if not isinstance(retrieved_app_id, str):
                logger.warning(f"Config.get_app_id() returned unexpected type {type(retrieved_app_id)} or None. Falling back to DEFAULT_APP_ID.")
            else:
                final_app_id = retrieved_app_id

        except Exception as e:
            # Catch potential errors during Config instantiation or property access
            logger.error(f"Failed to instantiate Config or retrieve App ID: {e}. Falling back to DEFAULT_APP_ID.")
            # self.config might not be initialized here, depending on where the exception occurred.
            # Ensure we have a default config object for later use if initialization failed midway.
            if not hasattr(self, 'config'):
                try:
                    self.config = Config(app_id=DEFAULT_APP_ID, max_history=50, refresh_rate=500)
                except Exception:
                    # If even a fallback config fails, we are in a bad state, but we must proceed
                    # with the hardcoded app_id to allow the app to attempt to start.
                    self.config = None

        # 3. Call the superclass constructor with the resolved application ID.
        super().__init__(application_id=final_app_id,
                         flags=Gio.ApplicationFlags.FLAGS_NONE)

        # Hold references to core components
        self.history_manager = None
        self.clipboard_monitor = None
        self.main_window = None

        # Get the system clipboard
        self.clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)

        logger.info("ClipboardApp initialized.")

    def _on_clipboard_text_detected(self, text):
        """
        Callback for when new text is detected on the clipboard.

        This method is now a class member to avoid scope issues during startup.
        It adds the text to the history and updates the UI if the window is active.
        """
        if text:
            logger.debug(f"New text detected, adding to history: {text[:20]}...")
            self.history_manager.add_item(text)
            # If window is open, trigger a refresh
            # Check if self.main_window exists and if search_entry is initialized
            if self.main_window and self.main_window.search_entry:
                # Check if search is empty to avoid disrupting user search
                # or force refresh logic depending on UX preference.
                # Here we refresh based on current state.
                search_query = self.main_window.search_entry.get_text().strip()
                self.main_window.refresh_history_list(search_query)

    def do_startup(self):
        """
        Called when the application starts.

        This method initializes the core components (HistoryManager and
        ClipboardMonitor) and connects them before any window is shown.
        It also calls the parent do_startup to handle GTK specific startup.
        """
        Gtk.Application.do_startup(self)
        logger.info("Application starting up...")

        try:
            # 1. Initialize History Manager
            # Ensure the storage directory exists to prevent IOErrors
            
            # Use the global DEFAULT_STORAGE_PATH variable which is now guaranteed to exist
            storage_path = DEFAULT_STORAGE_PATH

            # Handle cases where storage_path is just a filename (dirname is empty)
            # or is an absolute path. os.makedirs requires a valid directory string.
            storage_dir = os.path.dirname(storage_path)
            if not storage_dir:
                storage_dir = '.'
            
            # os.makedirs with exist_ok=True is atomic and handles the directory creation safely.
            os.makedirs(storage_dir, exist_ok=True)

            self.history_manager = HistoryManager(
                max_size=self.config.get_max_history_size() if self.config else 50,
                storage_path=storage_path
            )

            # Load history from disk if available
            self.history_manager.load_from_disk()
            logger.info(f"HistoryManager initialized. Loaded items: {len(self.history_manager.get_history())}")

            # 2. Initialize Clipboard Monitor
            # Use the class method 'self._on_clipboard_text_detected' instead of a nested function.
            # This ensures that the callback has access to 'self' via the bound method,
            # and avoids UnboundLocalError or scope issues related to 'self.main_window' initialization.
            self.clipboard_monitor = ClipboardMonitor(
                clipboard=self.clipboard,
                callback=self._on_clipboard_text_detected
            )
            self.clipboard_monitor.connect_signals()
            logger.info("ClipboardMonitor connected and listening.")

        except Exception as e:
            logger.critical(f"Failed during startup: {e}", exc_info=True)
            # Notify the user if possible (simple dialog)
            dialog = Gtk.MessageDialog(
                transient_for=None,
                flags=0,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.CLOSE,
                text="Startup Error"
            )
            dialog.format_secondary_text(f"Could not initialize core components: {e}")
            dialog.run()
            dialog.destroy()
            self.quit()

    def do_shutdown(self):
        """
        Called when the application is shutting down.

        This ensures that the history is saved to disk even if the application
        is closed via a system signal (e.g., SIGTERM) or session logout,
        which might not trigger the window's 'destroy' signal.
        """
        logger.info("Application shutting down. Saving history...")
        try:
            if self.history_manager:
                self.history_manager.save_to_disk()
        except Exception as e:
            logger.error(f"Failed to save history on shutdown: {e}")
        finally:
            # Ensure the parent class shutdown logic runs
            Gtk.Application.do_shutdown(self)

    def do_activate(self):
        """
        Called when the application is activated.

        This happens after startup. It creates and shows the MainWindow.
        If the window already exists, it brings it to the front (focus).
        """
        logger.info("Application activating...")
        
        # We only allow one window
        if not self.main_window:
            self.main_window = MainWindow(
                application=self,
                history_manager=self.history_manager
            )
            self.main_window.setup_ui()
            
            # Connect the destroy signal to ensure proper cleanup
            # Note: Gtk.Application windows are automatically managed, 
            # but explicit cleanup ensures monitors stop.
            self.main_window.connect("destroy", self.on_window_destroy)

        # Present the window to the user
        self.main_window.bring_to_front()
        logger.info("Main window activated.")

    def on_window_destroy(self, widget):
        """
        Handle the window destroy event.

        Ensures history is saved to disk before the application fully quits.
        Note: While do_shutdown is the safer catch-all, this handles immediate
        window closure requests manually.
        """
        logger.info("Window destroyed. Saving history...")
        try:
            if self.history_manager:
                self.history_manager.save_to_disk()
        except Exception as e:
            logger.error(f"Failed to save history on exit: {e}")

    def main(self):
        """
        The entry point for the application run loop.

        Calls the parent run() method which enters the GTK main loop.
        """
        logger.info("Running application...")
        self.run(None)

# Note: The actual execution block (if __name__ == "__main__")
# should reside in main.py as per the project structure provided,
# importing this class and invoking main().