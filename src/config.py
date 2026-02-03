"""
Configuration module for the Clipboard History Manager.

This module handles application-wide configuration, including constants
for the application ID, history limits, and UI refresh rates. It also
provides a mechanism to override these defaults via environment variables.
"""

import os
import logging

# Configure logging for the configuration module
logger = logging.getLogger(__name__)

# Default values
DEFAULT_APP_ID = "com.example.clipboard_history"
DEFAULT_MAX_HISTORY_SIZE = 50
DEFAULT_UI_REFRESH_RATE = 500  # milliseconds

class Config:
    """
    Manages application configuration.

    Attributes:
        _app_id (str): The unique application identifier.
        _max_history_size (int): The maximum number of items to keep in history.
        _ui_refresh_rate (int): The refresh rate for the UI in milliseconds.
    """

    def __init__(self, app_id=None, max_history=None, refresh_rate=None):
        """
        Initialize the configuration object.

        Args:
            app_id (str, optional): The application ID. Defaults to DEFAULT_APP_ID.
            max_history (int, optional): Maximum history size. Defaults to DEFAULT_MAX_HISTORY_SIZE.
            refresh_rate (int, optional): UI refresh rate in ms. Defaults to DEFAULT_UI_REFRESH_RATE.
        """
        # Use provided values or fallback to environment variables, then defaults
        self._app_id = app_id or os.getenv("CLIPBOARD_APP_ID", DEFAULT_APP_ID)
        
        try:
            self._max_history_size = int(max_history or os.getenv("CLIPBOARD_MAX_HISTORY", DEFAULT_MAX_HISTORY_SIZE))
        except ValueError:
            logger.warning("Invalid CLIPBOARD_MAX_HISTORY environment variable. Using default.")
            self._max_history_size = DEFAULT_MAX_HISTORY_SIZE

        try:
            self._ui_refresh_rate = int(refresh_rate or os.getenv("CLIPBOARD_REFRESH_RATE", DEFAULT_UI_REFRESH_RATE))
        except ValueError:
            logger.warning("Invalid CLIPBOARD_REFRESH_RATE environment variable. Using default.")
            self._ui_refresh_rate = DEFAULT_UI_REFRESH_RATE

    def get_app_id(self):
        """
        Get the application ID.

        Returns:
            str: The application ID.
        """
        return self._app_id

    def get_max_history_size(self):
        """
        Get the maximum history size.

        Returns:
            int: The maximum number of clipboard items to store.
        """
        return self._max_history_size

    def get_ui_refresh_rate(self):
        """
        Get the UI refresh rate.

        Returns:
            int: The refresh rate in milliseconds.
        """
        return self._ui_refresh_rate

    def set_max_history_size(self, size):
        """
        Set the maximum history size.

        Args:
            size (int): The new maximum history size. Must be greater than 0.
        
        Raises:
            ValueError: If size is not a positive integer.
        """
        if not isinstance(size, int) or size < 1:
            raise ValueError("max_history_size must be a positive integer")
        
        self._max_history_size = size
        logger.info(f"Max history size updated to: {size}")

    def set_ui_refresh_rate(self, rate):
        """
        Set the UI refresh rate.

        Args:
            rate (int): The new refresh rate in milliseconds. Must be positive.

        Raises:
            ValueError: If rate is not a positive integer.
        """
        if not isinstance(rate, int) or rate < 1:
            raise ValueError("ui_refresh_rate must be a positive integer")
            
        self._ui_refresh_rate = rate
        logger.info(f"UI refresh rate updated to: {rate} ms")