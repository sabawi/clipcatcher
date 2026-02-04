"""
Configuration module for the Clipboard History Manager.

This module handles application-wide configuration, including constants
for the application ID, history limits, and UI refresh rates. It also
provides a mechanism to override these defaults via environment variables
and persist user preferences to disk.
"""

import os
import logging
import json

# Configure logging for the configuration module
logger = logging.getLogger(__name__)

# Default values
DEFAULT_APP_ID = "com.example.clipboard_history"
DEFAULT_MAX_HISTORY_SIZE = 50
DEFAULT_UI_REFRESH_RATE = 500  # milliseconds
DEFAULT_THEME = "dark"  # Default theme: "dark" or "light"

class Config:
    """
    Manages application configuration.

    Attributes:
        _app_id (str): The unique application identifier.
        _max_history_size (int): The maximum number of items to keep in history.
        _ui_refresh_rate (int): The refresh rate for the UI in milliseconds.
        _theme (str): The UI theme - "dark" or "light".
    """

    def __init__(self, app_id=None, max_history=None, refresh_rate=None, theme=None):
        """
        Initialize the configuration object.

        Args:
            app_id (str, optional): The application ID. Defaults to DEFAULT_APP_ID.
            max_history (int, optional): Maximum history size. Defaults to DEFAULT_MAX_HISTORY_SIZE.
            refresh_rate (int, optional): UI refresh rate in ms. Defaults to DEFAULT_UI_REFRESH_RATE.
            theme (str, optional): UI theme ("dark" or "light"). Defaults to DEFAULT_THEME.
        """
        # Determine config file path
        config_home = os.environ.get('XDG_CONFIG_HOME', os.path.expanduser('~/.config'))
        self._config_dir = os.path.join(config_home, 'gnome_clipboard_manager')
        self._config_file = os.path.join(self._config_dir, 'config.json')

        # Ensure config directory exists
        os.makedirs(self._config_dir, exist_ok=True)

        # Load saved config or use defaults
        saved_config = self._load_config()

        # Use provided values, then saved config, then environment variables, then defaults
        self._app_id = app_id or saved_config.get('app_id') or os.getenv("CLIPBOARD_APP_ID", DEFAULT_APP_ID)

        try:
            max_hist = max_history or saved_config.get('max_history_size')
            self._max_history_size = int(max_hist or os.getenv("CLIPBOARD_MAX_HISTORY", DEFAULT_MAX_HISTORY_SIZE))
        except (ValueError, TypeError):
            logger.warning("Invalid max_history_size value. Using default.")
            self._max_history_size = DEFAULT_MAX_HISTORY_SIZE

        try:
            rate = refresh_rate or saved_config.get('ui_refresh_rate')
            self._ui_refresh_rate = int(rate or os.getenv("CLIPBOARD_REFRESH_RATE", DEFAULT_UI_REFRESH_RATE))
        except (ValueError, TypeError):
            logger.warning("Invalid ui_refresh_rate value. Using default.")
            self._ui_refresh_rate = DEFAULT_UI_REFRESH_RATE

        # Theme: use provided, then saved, then environment, then default (dark)
        self._theme = theme or saved_config.get('theme') or os.getenv("CLIPBOARD_THEME", DEFAULT_THEME)
        # Validate theme value
        if self._theme not in ('dark', 'light'):
            logger.warning(f"Invalid theme '{self._theme}'. Using default: dark")
            self._theme = DEFAULT_THEME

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

    def get_theme(self):
        """
        Get the current theme.

        Returns:
            str: The theme name ("dark" or "light").
        """
        return self._theme

    def set_theme(self, theme):
        """
        Set the UI theme.

        Args:
            theme (str): The theme to set - "dark" or "light".

        Raises:
            ValueError: If theme is not "dark" or "light".
        """
        if theme not in ('dark', 'light'):
            raise ValueError("theme must be 'dark' or 'light'")

        self._theme = theme
        logger.info(f"Theme updated to: {theme}")
        self._save_config()

    def _load_config(self):
        """
        Load configuration from disk.

        Returns:
            dict: The loaded configuration or empty dict if no config exists.
        """
        try:
            if os.path.exists(self._config_file):
                with open(self._config_file, 'r') as f:
                    config = json.load(f)
                    logger.debug(f"Loaded config from {self._config_file}")
                    return config
        except Exception as e:
            logger.warning(f"Failed to load config: {e}")
        return {}

    def _save_config(self):
        """
        Save configuration to disk.
        """
        try:
            config = {
                'app_id': self._app_id,
                'max_history_size': self._max_history_size,
                'ui_refresh_rate': self._ui_refresh_rate,
                'theme': self._theme
            }
            with open(self._config_file, 'w') as f:
                json.dump(config, f, indent=2)
            logger.debug(f"Saved config to {self._config_file}")
        except Exception as e:
            logger.error(f"Failed to save config: {e}")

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
        self._save_config()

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
        self._save_config()