"""
MainWindow Module
Provides the main user interface for the Clipboard History Manager.
"""

import logging
import os
import subprocess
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

        # Get theme from config, default to dark
        self.current_theme = getattr(application, 'config', None)
        if self.current_theme:
            self.current_theme = self.current_theme.get_theme()
        else:
            self.current_theme = 'dark'

        # CSS provider for dynamic theme switching
        self._css_provider = None

        # Apply CSS styling with current theme
        self._apply_css_styling(self.current_theme)

        # Initialize a lock for thread-safe access to history data.
        self._data_lock = threading.Lock()

        # Track the current search query ID to validate thread results
        self._current_search_id = 0
        self._search_timeout_id = None

        self.clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)

        # Guard against double initialization
        self._ui_initialized = False

        # xdotool availability cache (None = not checked yet, True/False = result)
        self._xdotool_available = None

        # Sidebar panel configuration - window always visible
        self.set_default_size(350, 800)  # Narrower, taller like a sidebar
        self.set_border_width(5)

        # Position on right side of screen
        self.set_position(Gtk.WindowPosition.CENTER)

        # Window behavior for sidebar panel
        self.set_keep_above(True)  # Keep on top
        self.set_skip_taskbar_hint(True)  # Don't show in taskbar
        self.set_skip_pager_hint(True)  # Don't show in pager
        self.set_decorated(True)  # Keep decorations for moving/resizing
        self.set_resizable(True)

        # Don't allow hiding - always stay visible
        self.connect("delete-event", self._on_delete_event)

        # Setup the UI components
        self.setup_ui()

        # Initial population of the list
        self.refresh_history_list()

        # Connect the destroy signal
        self.connect("destroy", self.on_destroy)

        # Note: Window is shown by do_activate() - don't show here
        # to avoid GTK lifecycle conflicts

        logger.info("MainWindow initialized as sidebar panel.")

    def setup_ui(self):
        """
        Constructs the UI layout.
        Includes a SearchBar at the top and a TreeView for the list below.
        """
        # Guard against double initialization
        if self._ui_initialized:
            logger.warning("setup_ui() called twice - ignoring duplicate call")
            return

        # Main vertical box container
        self.vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.set_default_size(600, 400)
        self.set_border_width(10)

        # Clear any existing child widgets to avoid GTK warnings
        for child in self.get_children():
            self.remove(child)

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
        self.scrolled_window.set_shadow_type(Gtk.ShadowType.NONE)
        # Background color is now controlled by CSS based on theme
        self.vbox.pack_start(self.scrolled_window, True, True, 0)
        logger.debug(f"ScrolledWindow visibility after pack: {self.scrolled_window.get_visible()}")

        # TreeView setup
        self.liststore = Gtk.ListStore(str, str)  # Preview Text, Full Text
        self.treeview = Gtk.TreeView()
        self.treeview.set_headers_visible(False)

        # CRITICAL: Disable TreeView's built-in search to prevent second window popup
        # Must set search column BEFORE disabling search for it to work properly
        self.treeview.set_search_column(-1)  # Disable search column first
        self.treeview.set_enable_search(False)  # Then disable search
        self.treeview.set_search_entry(None)   # Ensure no search entry is set

        # Column for preview
        self.renderer_text = Gtk.CellRendererText()
        self.renderer_text.set_property("ellipsize", Pango.EllipsizeMode.END)
        self.renderer_text.set_property("font", "Sans 12")  # Increase font size
        # Text color will be controlled by CSS, not hardcoded
        self.column_text = Gtk.TreeViewColumn("Content", self.renderer_text, text=0)
        self.treeview.append_column(self.column_text)
        self.treeview.set_model(self.liststore)

        # Add TreeView to ScrolledWindow FIRST, then show
        # CRITICAL: Calling show_all() before adding to parent causes separate window
        self.scrolled_window.add(self.treeview)

        # Debug: Ensure the TreeView is bound to the ListStore
        logger.debug(f"TreeView model length: {self.liststore.iter_n_children() if self.liststore else 0}")

        # Connect TreeView signals
        self.treeselection = self.treeview.get_selection()
        self.treeselection.connect("changed", self.on_selection_changed)
        self.treeview.connect("row-activated", self.on_item_activated)

        # Buttons at the bottom
        self.button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.vbox.pack_start(self.button_box, False, False, 0)

        # Theme toggle button
        theme_icon = "🌙" if self.current_theme == 'dark' else "☀️"
        self._theme_button = Gtk.Button(label=f"{theme_icon} {self.current_theme.title()}")
        self._theme_button.connect("clicked", lambda btn: self._toggle_theme())
        self.button_box.pack_start(self._theme_button, False, False, 0)

        self.clear_button = Gtk.Button(label="Clear History")
        self.clear_button.connect("clicked", self.on_clear_clicked)
        self.button_box.pack_end(self.clear_button, False, False, 0)

        # Apply button styling based on current theme
        self._update_button_colors()
        
        # Status bar label
        self.status_label = Gtk.Label()
        self.status_label.set_halign(Gtk.Align.START)
        self.vbox.pack_start(self.status_label, False, False, 0)

        # Mark UI as initialized
        self._ui_initialized = True
        logger.debug("setup_ui() completed")

    def refresh_history_list(self, search_query=""):
        """
        Refreshes the TreeView with data from HistoryManager.
        Uses a debounce timer to prevent rapid thread creation on keystrokes.

        :param search_query: Optional string to filter history items.
        """
        logger.debug(f"Refreshing history list with search query: '{search_query}'")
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

            logger.debug(f"Retrieved {len(raw_items)} raw history items")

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

            logger.debug(f"Processed {len(processed_items)} items for search query: '{search_query}'")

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
            logger.debug(f"Skipping update: search_id {search_id} != current {self._current_search_id}")
            return

        logger.debug(f"Updating ListStore with {len(items)} items")
        self.liststore.clear()
        
        # Batch append or single append. Since we processed in background, 
        # we just append here.
        for preview, full_text in items:
            self.liststore.append([preview, full_text])
            
        # Update status
        self.status_label.set_text(f"Total items: {len(items)}")

        # Force TreeView to refresh
        self.treeview.queue_draw()
        self.treeview.queue_resize()
        self.scrolled_window.queue_resize()
        self.vbox.queue_resize()
        self.queue_resize()

        # Ensure the TreeView is properly connected to the ListStore
        self.treeview.set_model(self.liststore)

        # Force a redraw of the TreeView and ScrolledWindow
        GLib.idle_add(lambda: self.treeview.queue_draw())
        GLib.idle_add(lambda: self.scrolled_window.queue_draw())
        GLib.idle_add(lambda: self.treeview.queue_resize())
        GLib.idle_add(lambda: self.scrolled_window.queue_resize())

        # Force a redraw of the MainWindow
        GLib.idle_add(lambda: self.queue_resize())
        GLib.idle_add(lambda: self.queue_draw())
        self.treeview.expand_all()  # Expand all rows to ensure visibility
        self.treeview.show_all()

        # Force a redraw of the TreeView and ScrolledWindow
        GLib.idle_add(lambda: self.treeview.queue_draw())
        GLib.idle_add(lambda: self.scrolled_window.queue_draw())
        GLib.idle_add(lambda: self.treeview.queue_resize())
        GLib.idle_add(lambda: self.scrolled_window.queue_resize())
        logger.debug(f"TreeView model length after update: {self.liststore.iter_n_children() if self.liststore else 0}")

        # Re-enable widgets
        self.search_entry.set_sensitive(True)
        self.clear_button.set_sensitive(True)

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

    def _apply_css_styling(self, theme='dark'):
        """
        Apply explicit GTK CSS styling based on the selected theme.

        Args:
            theme (str): The theme to apply - 'dark' or 'light'.
        """
        # Remove existing provider if present
        if self._css_provider:
            try:
                Gtk.StyleContext.remove_provider_for_screen(
                    Gdk.Screen.get_default(),
                    self._css_provider
                )
            except Exception as e:
                logger.debug(f"Error removing old CSS provider: {e}")

        self._css_provider = Gtk.CssProvider()

        # Define colors for both themes
        if theme == 'dark':
            css_data = b"""
            /* Main window background - dark */
            window {
                background-color: #1e1e1e;
            }

            /* TreeView styling - dark theme */
            treeview {
                background-color: #2d2d2d;
                color: #e0e0e0;
                font-size: 12pt;
            }

            /* TreeView rows - dark */
            treeview.view {
                background-color: #2d2d2d;
                color: #e0e0e0;
            }

            /* Selected row - dark */
            treeview:selected {
                background-color: #4a90d9;
                color: #ffffff;
            }

            /* TreeView cells - dark */
            treeview.view cell {
                color: #e0e0e0;
                background-color: #2d2d2d;
                font-weight: bold;
                font-size: 12pt;
            }

            /* Entry/search styling - dark */
            entry {
                background-color: #3d3d3d;
                color: #e0e0e0;
                font-size: 11pt;
                border: 1px solid #555555;
            }

            entry:focus {
                border: 1px solid #4a90d9;
            }

            /* Button styling - dark */
            button {
                background-color: #3d3d3d;
                color: #e0e0e0;
                font-size: 11pt;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 6px 12px;
            }

            button:hover {
                background-color: #4d4d4d;
                border-color: #666666;
            }

            button:active {
                background-color: #5d5d5d;
            }

            /* Button internal box - dark */
            button box {
                background-color: transparent;
                color: #e0e0e0;
            }

            /* Button label - dark */
            button label {
                color: #e0e0e0;
                font-size: 11pt;
            }

            /* Label styling - dark */
            label {
                color: #e0e0e0;
                font-size: 11pt;
            }

            /* Scrolled window - dark */
            scrolledwindow {
                background-color: #2d2d2d;
            }

            /* Status bar - dark */
            .status-label {
                color: #888888;
            }
            """
        else:  # light theme
            css_data = b"""
            /* Main window background - light */
            window {
                background-color: #ffffff;
            }

            /* TreeView styling - light */
            treeview {
                background-color: #ffffff;
                color: #000000;
                font-size: 12pt;
            }

            /* TreeView rows - light */
            treeview.view {
                background-color: #ffffff;
                color: #000000;
            }

            /* Selected row - light */
            treeview:selected {
                background-color: #4a90d9;
                color: #ffffff;
            }

            /* TreeView cells - light */
            treeview.view cell {
                color: #000000;
                background-color: #ffffff;
                font-weight: bold;
                font-size: 12pt;
            }

            /* Entry/search styling - light */
            entry {
                background-color: #ffffff;
                color: #000000;
                font-size: 11pt;
                border: 1px solid #cccccc;
            }

            entry:focus {
                border: 1px solid #4a90d9;
            }

            /* Button styling - light */
            button {
                background-color: #f0f0f0;
                color: #000000;
                font-size: 11pt;
                border: 1px solid #cccccc;
                border-radius: 4px;
                padding: 6px 12px;
            }

            button:hover {
                background-color: #e0e0e0;
                border-color: #bbbbbb;
            }

            button:active {
                background-color: #d0d0d0;
            }

            /* Button internal box - light */
            button box {
                background-color: transparent;
                color: #000000;
            }

            /* Button label - light */
            button label {
                color: #000000;
                font-size: 11pt;
            }

            /* Label styling - light */
            label {
                color: #000000;
                font-size: 11pt;
            }

            /* Scrolled window - light */
            scrolledwindow {
                background-color: #ffffff;
            }
            """

        # Apply the CSS to the window
        try:
            self._css_provider.load_from_data(css_data)
            Gtk.StyleContext.add_provider_for_screen(
                Gdk.Screen.get_default(),
                self._css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
            logger.info(f"CSS applied successfully - {theme} theme")
        except Exception as e:
            logger.error(f"Failed to apply CSS: {e}")

    def _toggle_theme(self):
        """
        Toggle between light and dark themes.
        Updates the CSS styling and saves the preference to config.
        """
        if self.current_theme == 'dark':
            self.current_theme = 'light'
        else:
            self.current_theme = 'dark'

        # Apply the new theme
        self._apply_css_styling(self.current_theme)

        # Update the theme button label
        if hasattr(self, '_theme_button'):
            icon = "🌙" if self.current_theme == 'dark' else "☀️"
            self._theme_button.set_label(f"{icon} {self.current_theme.title()}")

        # Update button colors programmatically
        self._update_button_colors()

        # Save to config if available
        if self.app and hasattr(self.app, 'config') and self.app.config:
            try:
                self.app.config.set_theme(self.current_theme)
                logger.info(f"Theme saved to config: {self.current_theme}")
            except Exception as e:
                logger.error(f"Failed to save theme: {e}")

        logger.info(f"Theme toggled to: {self.current_theme}")

    def _update_button_colors(self):
        """
        Apply per-widget CSS styling to buttons for proper theme support.
        Uses GtkCssProvider at the widget level for reliable styling.
        """
        # Define CSS for each theme
        if self.current_theme == 'dark':
            button_css = """
                * {
                    background-color: #3d3d3d;
                    color: #e0e0e0;
                    border: 1px solid #555555;
                    border-radius: 4px;
                }
                *:hover {
                    background-color: #4d4d4d;
                }
                *:active {
                    background-color: #5d5d5d;
                }
            """
        else:
            button_css = """
                * {
                    background-color: #f0f0f0;
                    color: #000000;
                    border: 1px solid #cccccc;
                    border-radius: 4px;
                }
                *:hover {
                    background-color: #e0e0e0;
                }
                *:active {
                    background-color: #d0d0d0;
                }
            """

        # List of buttons to style
        buttons = []
        if hasattr(self, '_theme_button'):
            buttons.append(self._theme_button)
        if hasattr(self, 'clear_button'):
            buttons.append(self.clear_button)

        for button in buttons:
            try:
                # Create specific CSS with widget class selector for this button
                # Use a unique class name for each button type
                button_name = 'theme-button' if button == self._theme_button else 'clear-button'
                specific_css = f"""
                    .{button_name} {{
                        background-color: {'#3d3d3d' if self.current_theme == 'dark' else '#f0f0f0'};
                        color: {'#e0e0e0' if self.current_theme == 'dark' else '#000000'};
                        border: 1px solid {'#555555' if self.current_theme == 'dark' else '#cccccc'};
                        border-radius: 4px;
                        padding: 6px 12px;
                    }}
                    .{button_name}:hover {{
                        background-color: {'#4d4d4d' if self.current_theme == 'dark' else '#e0e0e0'};
                    }}
                    .{button_name}:active {{
                        background-color: {'#5d5d5d' if self.current_theme == 'dark' else '#d0d0d0'};
                    }}
                    .{button_name} label {{
                        color: {'#e0e0e0' if self.current_theme == 'dark' else '#000000'};
                    }}
                """

                # Add style class to button
                style_context = button.get_style_context()
                style_context.add_class(button_name)

                # Remove old provider if exists
                if hasattr(button, '_css_provider'):
                    style_context.remove_provider(button._css_provider)

                # Create and apply new provider
                provider = Gtk.CssProvider()
                provider.load_from_data(specific_css.encode())
                button._css_provider = provider

                style_context.add_provider(
                    provider,
                    Gtk.STYLE_PROVIDER_PRIORITY_USER
                )

                # Force complete restyle
                button.reset_style()
                button.queue_draw()

                # Also explicitly style child label
                for child in button.get_children():
                    if isinstance(child, Gtk.Label):
                        child_context = child.get_style_context()
                        child_context.add_provider(
                            provider,
                            Gtk.STYLE_PROVIDER_PRIORITY_USER
                        )
                        child.reset_style()
                        child.queue_draw()

            except Exception as e:
                logger.debug(f"Error styling button: {e}")

    def _style_dialog(self, dialog):
        """
        Apply theme styling to the entire dialog including background, message, and buttons.

        Args:
            dialog: A Gtk.Dialog or Gtk.MessageDialog instance.
        """
        if self.current_theme == 'dark':
            dialog_css = """
                * {
                    background-color: #2d2d2d;
                    color: #e0e0e0;
                }
                messagedialog {
                    background-color: #2d2d2d;
                }
                dialog {
                    background-color: #2d2d2d;
                }
                label {
                    color: #e0e0e0;
                }
                button {
                    background-color: #3d3d3d;
                    color: #e0e0e0;
                    border: 1px solid #555555;
                    border-radius: 4px;
                    padding: 6px 12px;
                }
                button:hover {
                    background-color: #4d4d4d;
                }
                button:active {
                    background-color: #5d5d5d;
                }
            """
        else:
            dialog_css = """
                * {
                    background-color: #ffffff;
                    color: #000000;
                }
                messagedialog {
                    background-color: #ffffff;
                }
                dialog {
                    background-color: #ffffff;
                }
                label {
                    color: #000000;
                }
                button {
                    background-color: #f0f0f0;
                    color: #000000;
                    border: 1px solid #cccccc;
                    border-radius: 4px;
                    padding: 6px 12px;
                }
                button:hover {
                    background-color: #e0e0e0;
                }
                button:active {
                    background-color: #d0d0d0;
                }
            """

        try:
            # Create provider for the entire dialog
            provider = Gtk.CssProvider()
            provider.load_from_data(dialog_css.encode())

            # Apply to dialog's style context
            dialog.get_style_context().add_provider(
                provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 200
            )

            # Recursively style all children
            def style_widget(widget):
                if isinstance(widget, Gtk.Button):
                    widget.get_style_context().add_provider(
                        provider,
                        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 200
                    )
                elif isinstance(widget, Gtk.Label):
                    widget.get_style_context().add_provider(
                        provider,
                        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 200
                    )
                elif isinstance(widget, Gtk.Box):
                    widget.get_style_context().add_provider(
                        provider,
                        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 200
                    )

                # Recurse into children
                if hasattr(widget, 'get_children'):
                    for child in widget.get_children():
                        style_widget(child)

            style_widget(dialog)
            dialog.queue_draw()
        except Exception as e:
            logger.debug(f"Error styling dialog: {e}")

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

    def _is_xdotool_available(self):
        """
        Check if xdotool is installed and available.
        Caches the result to avoid repeated checks.

        :return: True if xdotool is available, False otherwise.
        """
        if self._xdotool_available is None:
            try:
                result = subprocess.run(
                    ['which', 'xdotool'],
                    capture_output=True,
                    check=False
                )
                self._xdotool_available = (result.returncode == 0)
                if not self._xdotool_available:
                    logger.warning("xdotool not found. Auto-paste feature will be disabled.")
            except Exception as e:
                logger.error(f"Error checking xdotool availability: {e}")
                self._xdotool_available = False
        return self._xdotool_available

    def _save_active_window(self):
        """
        Save the ID of the currently active window.
        This should be called before showing the clipboard history window.
        """
        if not self._is_xdotool_available():
            self._previous_window_id = None
            return

        try:
            result = subprocess.run(
                ['xdotool', 'getactivewindow'],
                capture_output=True,
                text=True,
                check=False
            )
            if result.returncode == 0:
                self._previous_window_id = result.stdout.strip()
                logger.debug(f"Saved previous window ID: {self._previous_window_id}")
            else:
                self._previous_window_id = None
                logger.warning(f"Failed to get active window: {result.stderr}")
        except Exception as e:
            logger.error(f"Error saving active window: {e}")
            self._previous_window_id = None

    def _paste_to_previous_window(self):
        """
        Activate the previous window and simulate Ctrl+V to paste.
        This method hides the history window, returns focus to the previous
        window, and sends the paste keystroke.
        """
        if not self._is_xdotool_available():
            logger.warning("xdotool not available. Cannot auto-paste.")
            return False

        if not self._previous_window_id:
            logger.warning("No previous window ID saved. Cannot auto-paste.")
            return False

        try:
            # Hide the clipboard history window first
            self.hide()

            # Give the window manager a moment to process the hide
            # This helps ensure focus returns properly
            import time
            time.sleep(0.1)

            # Activate the previous window
            result = subprocess.run(
                ['xdotool', 'windowactivate', self._previous_window_id],
                capture_output=True,
                check=False
            )
            if result.returncode != 0:
                logger.warning(f"Failed to activate window: {result.stderr}")
                return False

            # Give the window a moment to activate
            time.sleep(0.05)

            # Simulate Ctrl+V keystroke
            result = subprocess.run(
                ['xdotool', 'key', 'ctrl+v'],
                capture_output=True,
                check=False
            )
            if result.returncode != 0:
                logger.warning(f"Failed to send paste keystroke: {result.stderr}")
                return False

            logger.info("Auto-paste completed successfully")
            return True

        except Exception as e:
            logger.error(f"Error during auto-paste: {e}")
            return False

    def on_item_activated(self, widget, path, column):
        """
        Callback when a row is double-clicked or Enter is pressed.
        Copies the selected item to the clipboard and attempts to paste
        it into the previously focused window.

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

            # Attempt to paste into the previous window
            paste_success = self._paste_to_previous_window()

            if not paste_success:
                # If auto-paste failed, just hide the window so user can paste manually
                self.hide()
                logger.info("Auto-paste failed. Window hidden for manual paste.")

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

        # Style the entire dialog to match current theme
        self._style_dialog(dialog)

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
        For sidebar panel mode: Ensure window is visible and grab focus.
        """
        logger.info(f"bring_to_front() called - realizing and showing window")

        # Force window realization before showing
        if not self.get_realized():
            self.realize()

        # Map the window (make it visible in X11/Wayland)
        self.show()

        # Process pending events to ensure window appears
        while Gtk.events_pending():
            Gtk.main_iteration()

        # Now do full show_all for all widgets
        self.show_all()

        # Get the underlying GDK window
        gdk_window = self.get_window()
        if gdk_window:
            # Raise the window in stacking order
            gdk_window.raise_()
            # Focus it
            gdk_window.focus(Gdk.CURRENT_TIME)

        # Present is required for GTK ApplicationWindow
        self.present()

        # On Wayland, we cannot control window position
        # The compositor places it. We just ensure it's visible.
        # Log where it ended up
        gdk_window = self.get_window()
        if gdk_window:
            x, y = gdk_window.get_position()
            logger.info(f"Window visible at ({x},{y}) - compositor positioned")
        else:
            logger.warning("No GdkWindow available!")

        # Grab focus to ensure we can read clipboard
        self.grab_focus()

        # Force a refresh to show current clipboard content
        self.refresh_history_list()

    def _on_delete_event(self, widget, event):
        """
        Handle window close button - prevent closing, just minimize or do nothing.
        For sidebar panel mode, we keep the window always visible.
        """
        logger.debug("Delete event received - keeping window open (sidebar mode)")
        # Return True to prevent the window from being destroyed
        return True

    def position_on_right_side(self):
        """Position the window on the right side of the screen."""
        display = Gdk.Display.get_default()
        if display:
            monitor = display.get_primary_monitor()
            if monitor:
                geometry = monitor.get_geometry()
                # Calculate position: right side minus window width
                window_width = self.get_size()[0] if self.get_realized() else 350
                x = geometry.x + geometry.width - window_width - 20  # 20px margin
                y = geometry.y + 50  # 50px from top
                self.move(x, y)
                logger.debug(f"Positioned window at ({x}, {y})")

    def on_destroy(self, widget):
        """
        Handle window destroy event.
        """
        logger.debug("MainWindow destroy signal emitted.")