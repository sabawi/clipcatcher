import logging
from typing import Callable, Optional

from gi.repository import Gdk, Gtk, GLib

logger = logging.getLogger(__name__)

class ClipboardMonitor:
    """
    Observer for system clipboard events.

    This class monitors the GTK clipboard for changes in text content.
    When a change is detected, it retrieves the text asynchronously and invokes a
    callback function provided during initialization.
    """

    def __init__(self, clipboard: Gtk.Clipboard, callback: Callable[[str], None]):
        """
        Initialize the ClipboardMonitor.

        Args:
            clipboard (Gtk.Clipboard): The GTK clipboard object to monitor.
            callback (callable): A function to call when clipboard text changes.
                                 It should accept a single string argument (the text).
        """
        self.clipboard = clipboard
        self.callback = callback
        self._previous_text = None
        self._polling_id = None
        # Note: connect_signals() should be called explicitly by the caller
        # to avoid duplicate connections if the monitor is recreated

    def connect_signals(self):
        """Connect to the 'owner-change' signal of the clipboard."""
        # We use 'owner-change' as it is the standard signal to detect
        # when another application takes ownership of the clipboard.
        self.clipboard.connect('owner-change', self.on_clipboard_changed)
        logger.debug("Clipboard signal connected.")

    def start_polling(self):
        """Start polling the clipboard for changes as a fallback mechanism."""
        # Poll more frequently (200ms) to catch rapid copy actions
        # This is especially important on Wayland where clipboard access is restricted
        self._polling_id = GLib.timeout_add(200, self._poll_clipboard)
        logger.debug("Clipboard polling started (200ms interval).")

    def _poll_clipboard(self):
        """Poll the clipboard for text changes."""
        try:
            # Request text from clipboard - this works on Wayland when window is visible
            self.clipboard.request_text(self._on_text_received_poll)
        except Exception as e:
            logger.debug(f"Clipboard poll error: {e}")
        return True  # Continue polling

    def _on_text_received_poll(self, clipboard, text):
        """
        Callback for polled clipboard checks (background monitoring).
        This is separate from signal-triggered checks for better debugging.
        """
        if text:
            if text != self._previous_text:
                logger.info(f"POLL DETECTED: New text content (length: {len(text)})")
                logger.debug(f"Poll detected clipboard change: {repr(text[:30])}")
                self._previous_text = text
                try:
                    self.callback(text)
                except Exception as e:
                    logger.error(f"Error in clipboard callback: {e}", exc_info=True)
            else:
                # Same text as before, no change
                pass
        else:
            # No text in clipboard
            pass

    def on_clipboard_changed(self, clipboard, event):
        """
        Handle the clipboard change event.

        Args:
            clipboard (Gtk.Clipboard): The clipboard object.
            event (Gdk.EventOwnerChange): The event data.
        """
        logger.info("Clipboard trigger captured: owner-change signal received")
        # Use request_text() to initiate an asynchronous retrieval.
        # This avoids blocking the GTK main loop and prevents potential
        # deadlock states with the clipboard owner.
        clipboard.request_text(self._on_text_received)

    def _on_text_received(self, clipboard, text):
        """
        Callback function invoked when the clipboard text is retrieved.

        Args:
            clipboard (Gtk.Clipboard): The clipboard object.
            text (str): The retrieved text, or None if retrieval failed.
        """
        # Process only if text was successfully retrieved and it differs from
        # the last known state. This prevents redundant processing or empty signals.
        if text and text != self._previous_text:
            logger.info(f"Clipboard trigger captured: new text content detected (length: {len(text)})")
            logger.debug("Clipboard content changed.")
            self._previous_text = text
            try:
                self.callback(text)
            except Exception as e:
                logger.error(f"Error in clipboard callback: {e}", exc_info=True)

    def stop(self):
        """Stop the clipboard monitoring."""
        if self._polling_id:
            GLib.source_remove(self._polling_id)
            self._polling_id = None
            logger.debug("Clipboard polling stopped.")
