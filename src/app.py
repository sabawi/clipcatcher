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
import threading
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

        # Lock to prevent race conditions in window creation
        self._window_creation_lock = threading.Lock()
        self._window_being_created = False

        # Get the system clipboard
        self.clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)

        # Initialize notification support
        self._notification = None
        self._setup_notification()

        logger.info("ClipboardApp initialized.")

    def _setup_notification(self):
        """Setup desktop notification for clipboard events."""
        try:
            # Create a notification
            self._notification = Gio.Notification.new("Clipboard Updated")
            self._notification.set_body("Click to view clipboard history")
            # Use a standard icon
            self._notification.set_icon(Gio.ThemedIcon.new("edit-paste"))
            # Set priority to normal
            self._notification.set_priority(Gio.NotificationPriority.NORMAL)

            # Add a default action that activates the app
            self._notification.set_default_action("app.show-window")

            # Register the action
            show_action = Gio.SimpleAction.new("show-window", None)
            show_action.connect("activate", self._on_notification_clicked)
            self.add_action(show_action)

            logger.info("Notification support initialized")
        except Exception as e:
            logger.warning(f"Failed to setup notification: {e}")

    def _on_notification_clicked(self, action, param):
        """Handle notification click - activate and show the window."""
        logger.info("Notification clicked - activating window")
        self.activate()

    def _send_clipboard_notification(self, text_preview):
        """Send a notification when clipboard content changes.

        Tries multiple methods:
        1. Gio.Notification (GTK built-in)
        2. notify-send command (fallback)
        """
        # Truncate text for notification body
        preview = text_preview[:40] + "..." if len(text_preview) > 40 else text_preview

        # Method 1: Try Gio.Notification
        if self._notification:
            try:
                self._notification.set_body(f"Copied: {preview}")
                self.send_notification("clipboard-update", self._notification)
                logger.debug("Notification sent via Gio")
                return
            except Exception as e:
                logger.debug(f"Gio notification failed: {e}")

        # Method 2: Fallback to notify-send command
        try:
            import subprocess
            subprocess.run([
                'notify-send',
                '--app-name', 'Clipboard History',
                '--icon', 'edit-paste',
                'Clipboard Updated',
                f'Copied: {preview}'
            ], check=False, capture_output=True)
            logger.debug("Notification sent via notify-send")
        except Exception as e:
            logger.debug(f"notify-send failed: {e}")

    def _on_clipboard_text_detected(self, text):
        """
        Callback for when new text is detected on the clipboard.

        Adds the text to history and refreshes the sidebar panel.
        """
        if text:
            logger.info(f"CLIPBOARD DETECTED: New text (length: {len(text)})")
            self.history_manager.add_item(text)

            # Send notification (works on both X11 and Wayland)
            self._send_clipboard_notification(text)

            # Refresh the sidebar panel to show new item
            GLib.idle_add(self._do_activate_in_main_thread)

    def _do_activate_in_main_thread(self):
        """
        For sidebar panel mode: Just refresh the list to show new items.
        Window is always visible, so we just update the content.
        """
        logger.debug("Clipboard change detected - refreshing list...")

        # If window exists, refresh the list to show the new item
        if self.main_window:
            search_query = self.main_window.search_entry.get_text().strip() if self.main_window.search_entry else ""
            self.main_window.refresh_history_list(search_query)
            # Ensure window has focus for user interaction
            self.main_window.grab_focus()

        return False  # Remove from idle queue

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
            self.clipboard_monitor.start_polling()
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
        logger.info(f"do_activate() called - main_window exists: {self.main_window is not None}, being_created: {self._window_being_created}")

        # CRITICAL: All window state checks and creation MUST happen under the same lock
        # to prevent race conditions when multiple activate() calls happen simultaneously
        with self._window_creation_lock:
            # CASE 1: Window is currently being created by another thread
            if self._window_being_created:
                logger.debug("Window creation in progress by another call, waiting...")
                # Release lock and wait a bit for creation to complete
                pass  # Lock will be released, we'll check again below

            # CASE 2: No window exists and no one is creating one - we need to create it
            elif not self.main_window:
                self._window_being_created = True
                try:
                    logger.info("Creating MainWindow...")
                    # CRITICAL: Assign to self.main_window BEFORE releasing the lock
                    # so other threads see it immediately
                    self.main_window = MainWindow(
                        application=self,
                        history_manager=self.history_manager
                    )
                    # Connect destroy signal
                    self.main_window.connect("destroy", self.on_window_destroy)
                    logger.info(f"MainWindow created and assigned - ID: {id(self.main_window)}")
                except Exception as e:
                    logger.error(f"Failed to create MainWindow: {e}", exc_info=True)
                    self.main_window = None
                finally:
                    self._window_being_created = False
            else:
                logger.info(f"MainWindow already exists - ID: {id(self.main_window)}")

        # CASE 3: Window should now exist (either we just created it or it existed)
        # This is OUTSIDE the lock so we don't block other threads while raising
        if self.main_window:
            logger.info("Sidebar panel ready")
            # Position on right side if newly created
            if not self.main_window.get_realized():
                GLib.timeout_add(100, self._position_window_on_right)
            self.main_window.bring_to_front()
        else:
            logger.error("No main_window available to show!")

    def _position_window_on_right(self):
        """Position the window on the right side of the screen."""
        if self.main_window:
            self.main_window.position_on_right_side()
        return False  # Don't repeat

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
        finally:
            # CRITICAL: Set main_window to None so it can be recreated
            logger.info("Clearing main_window reference")
            self.main_window = None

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