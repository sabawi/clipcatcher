"""
MainWindow Module
Provides the main user interface for the Clipboard History Manager.
"""

import logging
import os
import sys
import threading

from gi.repository import Gtk, GLib, Gdk, Pango

# Path adjustment to ensure proper package imports
# If the application is run as a script directly (e.g., python src/ui/main_window.py)
# or if the PYTHONPATH is not set, this ensures the 'src' package is visible.
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Import sibling modules assuming the project structure is maintained.
# We remove the try-except block and allow the application to fail fast 
# if the Config class is missing, as environment configuration should be 
# handled correctly at entry points, not masked in module imports.
from src.config import Config

logger = logging.getLogger(__name__)

class MainWindow(Gtk.ApplicationWindow):
    """
    The main application window displaying the clipboard history.
    """

    def __init__(self, application, history_manager):
        """
        Initialize the MainWindow.

        :param application: The Gtk.Application instance.
        :param history_manager: Instance of HistoryManager to interact with data.
        """
        super().__init__(application=application, title="Clipboard History")
        
        self.app = application
        self.history_manager = history_manager
        
        # Initialize a lock for thread-safe access to history data.
        # We assume self.history_manager wraps the data structure that needs protecting.
        self._data_lock = threading.Lock()
        
        # Track the current search query ID to validate thread results
        self._current_search_id = 0
        self._search_timeout_id = None
        
        self.clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        
        # Default window size
        self.set_default_size(600, 400)
        self.set_border_width(10)
        
        # Apply CSS styling for visibility
        self._apply_css_styling()
        
        # Setup the UI components
        self.setup_ui()
        
        # Initial population of the list (non-blocking)
        self.refresh_history_list()

        # Connect the destroy signal to ensure clean exit if needed
        self.connect("destroy", self.on_destroy)

        logger.info("MainWindow initialized.")

    def _apply_css_styling(self):
        """
        Apply explicit GTK CSS styling to ensure text visibility.
        Sets dark text on white background with readable font size.
        """
        css_provider = Gtk.CssProvider()
        css_data = b"""
        /* Main window background */
        window {
            background-color: #ffffff;
        }
        
        /* TreeView styling */
        treeview {
            background-color: #ffffff;
            color: #000000;
            font-size: 11pt;
        }
        
        /* TreeView rows */
        treeview.view {
            background-color: #ffffff;
            color: #000000;
        }
        
        /* Selected row */
        treeview:selected {
            background-color: #4a90d9;
            color: #ffffff;
        }
        
        /* TreeView cells */
        treeview.view cell {
            color: #000000;
            background-color: #ffffff;
        }
        
        /* Entry/search styling */
        entry {
            background-color: #ffffff;
            color: #000000;
            font-size: 11pt;
        }
        
        /* Button styling */
        button {
            background-color: #f0f0f0;
            color: #000000;
            font-size: 11pt;
        }
        
        /* Label styling */
        label {
            color: #000000;
            font-size: 11pt;
        }
        
        /* Scrolled window */
        scrolledwindow {
            background-color: #ffffff;
        }
        """
        css_provider.load_from_data(css_data)
        
        # Apply CSS to the default screen
        screen = Gdk.Screen.get_default()
        if screen:
            style_context = Gtk.StyleContext()
            style_context.add_provider_for_screen(
                screen,
                css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        
        logger.debug("CSS styling applied for text visibility.")

    def setup_ui(self):
        """
        Constructs the UI layout.
        Includes a SearchBar at the top and a TreeView for the list below.
        """
        # Main vertical box container
        self.vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.add(self.vbox)

        # Search Entry
        self.search_entry = Gtk.Entry()
        self.search_entry.set_placeholder_text("Search clipboard history...")
        self.search_entry.connect("changed", self.on_search_text_changed)
        self.vbox.pack_start(self.search_entry, False, False, 0)

        # Scrolled Window for the list
        self.scrolled_window = Gtk.ScrolledWindow()
        self.scrolled_window.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.scrolled_window.set_vexpand(True)
        self.vbox.pack_start(self.scrolled_window, True, True, 0)

        # TreeView setup
        self.liststore = Gtk.ListStore(str, str)  # Preview Text, Full Text
        self.treeview = Gtk.TreeView(model=self.liststore)
        self.treeview.set_headers_visible(False)
        
        # Enable search via the TreeView as well
        self.treeview.set_search_entry(self.search_entry)

        # Column for preview with proper font and visibility settings
        self.renderer_text = Gtk.CellRendererText()
        self.renderer_text.set_property("ellipsize", Pango.EllipsizeMode.END)
        # Set font size and ensure text is visible with proper weight
        self.renderer_text.set_property("font", "Sans 11")
        self.renderer_text.set_property("foreground", "black")
        self.renderer_text.set_property("weight", Pango.Weight.NORMAL)
        self.renderer_text.set_property("size-points", 11)
        self.column_text = Gtk.TreeViewColumn("Content", self.renderer_text, text=0)
        self.column_text.set_expand(True)
        self.column_text.set_sizing(Gtk.TreeViewColumnSizing.AUTOSIZE)
        self.column_text.set_min_width(500)
        self.treeview.append_column(self.column_text)

        self.scrolled_window.add(self.treeview)

        # Connect TreeView signals
        self.treeselection = self.treeview.get_selection()
        self.treeselection.connect("changed", self.on_selection_changed)
        self.treeview.connect("row-activated", self.on_item_activated)

        # Buttons at the bottom
        self.button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.vbox.pack_start(self.button_box, False, False, 0)

        self.clear_button = Gtk.Button(label="Clear History")
        self.clear_button.connect("clicked", self.on_clear_clicked)
        self.button_box.pack_start(self.clear_button, True, True, 0)
        
        # Status bar label
        self.status_label = Gtk.Label()
        self.status_label.set_halign(Gtk.Align.START)
        self.vbox.pack_start(self.status_label, False, False, 0)

    def refresh_history_list(self, search_query=""):
        """
        Refreshes the TreeView with data from HistoryManager.
        Uses a debounce timer to prevent rapid thread creation on keystrokes.
        
        :param search_query: Optional string to filter history items.
        """
        # Remove existing timeout if any to reset the debounce timer
        if self._search_timeout_id:
            GLib.source_remove(self._search_timeout_id)
            self._search_timeout_id = None

        # Set a timeout of 300ms before actually triggering the background thread
        self._search_timeout_id = GLib.timeout_add(300, self._debounced_refresh_trigger, search_query)

    def _debounced_refresh_trigger(self, search_query):
        """
        Callback triggered after the debounce timer expires.
        Initiates the background thread and increments the search ID.
        """
        self._search_timeout_id = None
        
        # Increment the search ID to invalidate previous pending threads
        self._current_search_id += 1
        
        # Set widgets insensitive to indicate loading state
        self.search_entry.set_sensitive(False)
        self.clear_button.set_sensitive(False)
        self.status_label.set_text("Loading history...")

        # Pass the current ID to the thread so we can check validity later
        current_id = self._current_search_id
        thread = threading.Thread(target=self._process_history_loading, args=(search_query, current_id))
        thread.daemon = True
        thread.start()
        
        # Return False to remove the timeout source
        return False

    def _process_history_loading(self, search_query, search_id):
        """
        Worker thread method to retrieve and process history items.
        Performs potentially slow I/O and string manipulation off the UI thread.
        """
        try:
            # Retrieve raw data in a thread-safe manner to prevent race conditions
            # if the history manager's internal state is modified concurrently.
            with self._data_lock:
                raw_items = self.history_manager.get_history()
            
            processed_items = []
            
            # Filter and process items in the background
            query_lower = search_query.lower()
            for item in raw_items:
                # Basic filtering
                if search_query and query_lower not in item.lower():
                    continue
                
                # Sanitize/Truncate for preview
                # Strip newlines for clean UI
                preview = item.replace('\n', ' ')
                
                # Safe truncation respecting character boundaries
                if len(preview) > 50:
                    preview = preview[:50] + "..."
                
                # Store the tuple (preview, full_text)
                processed_items.append((preview, item))

            # Schedule the UI update on the main thread, passing the search_id
            GLib.idle_add(self._update_liststore_with_data, processed_items, search_id)
            
        except Exception as e:
            logger.error(f"Error loading history: {e}")
            # Schedule an error message update on the main thread
            GLib.idle_add(self._on_load_error, search_id)

    def _update_liststore_with_data(self, items, search_id):
        """
        Callback executed on the main GTK thread to populate the ListStore.
        Should be called via GLib.idle_add.
        Only updates the UI if the provided search_id matches the current state.
        
        :param items: List of tuples (preview_text, full_text) to add.
        :param search_id: The ID of the search request that generated this data.
        """
        # Only update if this result corresponds to the latest search request
        if search_id != self._current_search_id:
            return

        self.liststore.clear()
        
        # Batch append or single append. Since we processed in background, 
        # we just append here.
        for preview, full_text in items:
            self.liststore.append([preview, full_text])
            
        # Update status
        self.status_label.set_text(f"Total items: {len(items)}")
        
        # Re-enable widgets
        self.search_entry.set_sensitive(True)
        self.clear_button.set_sensitive(True)
        
        # Force the treeview to redraw to ensure visibility
        self.treeview.queue_draw()

    def _on_load_error(self, search_id):
        """
        Handle loading errors on the UI thread.
        Only updates UI if the error corresponds to the current search state.
        """
        if search_id != self._current_search_id:
            return

        self.status_label.set_text("Error loading history.")
        self.search_entry.set_sensitive(True)
        self.clear_button.set_sensitive(True)

    def on_search_text_changed(self, entry):
        """
        Callback when the search entry text changes.
        Initiates the debounced refresh logic.
        
        :param entry: The Gtk.Entry widget.
        """
        search_text = entry.get_text()
        # Trigger the debounced refresh
        self.refresh_history_list(search_text)

    def on_selection_changed(self, selection):
        """
        Callback when the selection in the TreeView changes.
        Updates the status bar with selection info.
        
        :param selection: The Gtk.TreeSelection object.
        """
        model, treeiter = selection.get_selected()
        if treeiter is not None:
            # logic for selection could go here (e.g., enable delete button)
            pass

    def on_item_activated(self, widget, path, column):
        """
        Callback when a row is double-clicked or Enter is pressed.
        Copies the selected item to the clipboard.
        
        :param widget: The TreeView.
        :param path: The TreePath of the activated row.
        :param column: The TreeViewColumn.
        """
        model = widget.get_model()
        treeiter = model.get_iter(path)
        
        if treeiter is not None:
            # Index 1 holds the full text
            full_text = model[treeiter][1]
            
            # Set text to clipboard
            # Pass -1 to let GTK calculate the byte length automatically
            self.clipboard.set_text(full_text, -1)
            logger.info(f"Item copied to clipboard: {full_text[:30]}...")
            
            # Optional: Provide visual feedback (e.g., hide window)
            # self.hide()

    def on_clear_clicked(self, button):
        """
        Callback for the Clear History button.
        Clears history and refreshes the view.
        
        :param button: The Button widget.
        """
        dialog = Gtk.MessageDialog(
            transient_for=self,
            flags=0,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text="Are you sure you want to clear the entire history?",
        )
        response = dialog.run()
        
        if response == Gtk.ResponseType.YES:
            # Acquire lock to ensure thread safety while mutating history
            with self._data_lock:
                self.history_manager.clear_history()
            
            self.refresh_history_list()
            logger.info("History cleared via UI.")
        
        dialog.destroy()

    def populate_list(self, items):
        """
        Public method to manually populate the list.
        Redirects to the background loading mechanism to ensure UI sensitivity 
        is managed correctly and to avoid blocking the main thread with string manipulation.
        """
        # We ignore the passed `items` and trigger a reload from the history manager.
        # This ensures that the UI sensitivity (disabled by refresh_history_list) is
        # correctly restored upon completion.
        self.refresh_history_list()

    def bring_to_front(self):
        """
        Brings the window to the front and presents it.
        Useful when showing the window from a background process.
        """
        self.present()
        # Ensure the window is on the current workspace
        self.show()

    def on_destroy(self, widget):
        """
        Handle window destroy event.
        """
        logger.debug("MainWindow destroy signal emitted.")
