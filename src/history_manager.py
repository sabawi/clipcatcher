import os
import json
import logging
from pathlib import Path
from typing import List, Any

logger = logging.getLogger(__name__)
# Maximum number of characters from a clipboard entry that will be written to the log.
# This prevents extremely large clipboard items (e.g., large blocks of code or binary data)
# from flooding the log file while still giving developers useful debugging information.
_LOG_CONTENT_MAX = 200

DEFAULT_MAX_SIZE = 50
DEFAULT_STORAGE_PATH = os.path.expanduser("~/.local/share/clipboard_history/history.json")

class HistoryManager:
    """
    Manages the clipboard history, including in-memory storage, 
    size limiting, and persistence to disk.
    """

    def __init__(self, max_size: int = DEFAULT_MAX_SIZE, storage_path: str = DEFAULT_STORAGE_PATH):
        """
        Initialize the HistoryManager.

        :param max_size: Maximum number of items to keep in history.
        :param storage_path: Path to the file where history will be persisted.
        """
        self.max_size = max_size
        self.storage_path = storage_path
        # History is stored internally as strings, but we support loading numbers from JSON
        self._history: List[str] = []
        
        # Ensure the directory for storage exists
        try:
            path_obj = Path(self.storage_path)
            path_obj.parent.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            logger.error(f"Failed to create storage directory {self.storage_path}: {e}")

        self.load_from_disk()

    def add_item(self, text: str) -> None:
        """
        Add a new text item to the history.
        
        :param text: The text content to add.
        """
        if self._history and self._history[0] == text:
            return

        # ----------------------------------------------------------------------
        # LOGGING: Record the exact content that is about to be added to history.
        # ----------------------------------------------------------------------
        # Represent the string safely (so newlines, tabs, etc., are visible) and
        # truncate it if it exceeds the configured limit.
        displayed = repr(text)
        if len(displayed) > _LOG_CONTENT_MAX:
            displayed = displayed[:_LOG_CONTENT_MAX] + "...[]"
        logger.info(f"Clipboard item added to history: {displayed}")

        self._history.insert(0, text)
        self._enforce_max_size()
        self.save_to_disk()

        # Avoid duplicates at the top of the stack
        if self._history and self._history[0] == text:
            return

        self._history.insert(0, text)
        self._enforce_max_size()
        self.save_to_disk()

    def get_history(self) -> List[str]:
        """
        Get the current list of history items.

        :return: A list of strings representing the clipboard history.
        """
        return self._history.copy()

    def clear_history(self) -> None:
        """
        Remove all items from the history.
        """
        self._history.clear()
        self.save_to_disk()

    def remove_item(self, index: int) -> None:
        """
        Remove an item at a specific index.

        :param index: The index of the item to remove.
        :raises IndexError: If the index is out of bounds of the history list.
        """
        if 0 <= index < len(self._history):
            self._history.pop(index)
            self.save_to_disk()
        else:
            raise IndexError(f"Attempted to remove index {index}, but history length is {len(self._history)}.")

    def _sanitize_string(self, s: str) -> str:
        """
        Sanitize a string to ensure it can be encoded to JSON UTF-8.
        Replaces invalid surrogates and removes control characters (except common whitespace).
        """
        # Encode with 'replace' to handle surrogate pairs and invalid characters
        encoded = s.encode('utf-8', errors='replace')
        decoded = encoded.decode('utf-8')
        
        # Filter out control characters, retaining common whitespace characters
        return ''.join(char if char.isprintable() or char in '\n\t\r' else '' for char in decoded)

    def save_to_disk(self) -> None:
        """
        Persist the current history to disk as JSON.
        Sanitizes strings to prevent serialization errors due to control characters or invalid surrogates.
        """
        try:
            # Sanitize history items before serialization
            sanitized_history = [self._sanitize_string(item) for item in self._history]
            
            with open(self.storage_path, 'w', encoding='utf-8') as f:
                json.dump(sanitized_history, f, ensure_ascii=False, indent=2)
        except (IOError, TypeError, json.JSONEncodeError) as e:
            logger.error(f"Failed to save history to disk: {e}")

    def load_from_disk(self) -> None:
        """
        Load history from disk if the file exists.
        Enforces maximum history size immediately after loading.
        Handles integers and floats in the JSON file by converting them to strings.
        """
        if not os.path.exists(self.storage_path):
            logger.info("No existing history file found. Starting with empty history.")
            return

        try:
            with open(self.storage_path, 'r', encoding='utf-8') as f:
                data: Any = json.load(f)
                
            if isinstance(data, list):
                # Validate types in the list.
                # We allow strings, integers, and floats, converting numbers to strings.
                # This preserves data that might have been copied as numbers,
                # while maintaining the internal List[str] type hint.
                valid_history = [str(item) for item in data if isinstance(item, (str, int, float))]
                # Assign the validated list to history
                self._history = valid_history
                # Enforce the maximum size limit immediately
                self._enforce_max_size()
            else:
                logger.warning("History file format invalid. Expected a list.")
        except json.JSONDecodeError as e:
            logger.error(f"Failed to decode history JSON: {e}")
        except (IOError, UnicodeDecodeError) as e:
            logger.error(f"Failed to read history file: {e}")

    def _enforce_max_size(self) -> None:
        """
        Internal method to truncate history if it exceeds max_size.
        """
        if len(self._history) > self.max_size:
            self._history = self._history[:self.max_size]