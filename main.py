#!/usr/bin/env python3
"""
Main entry point for the Clipboard History Manager application.

This script initializes the ClipboardApp instance and starts the GTK main loop.
It handles system arguments and basic error reporting.
"""

import sys
import logging
import traceback

# Configure logging immediately to ensure it captures any output
# from modules imported below (e.g., if src.app initializes logging).
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Attempt to import the application class.
# If the project structure is not set up correctly, this will fail gracefully.
try:
    from src.app import ClipboardApp
except ImportError as e:
    # In a production environment, you might want to check python path here.
    # For this specific architecture, we assume the script is run from the root directory.
    
    # 1. Print to stderr as a fallback (standard behavior)
    error_message = f"Error: Failed to import application modules: {e}\nPlease ensure you are running this script from the project root."
    print(error_message, file=sys.stderr)

    # 2. Attempt to use logging to a file (useful if launched via GUI where stderr is hidden)
    try:
        # Configure a separate file logger for this critical startup error
        file_logger = logging.getLogger('startup_error')
        file_logger.setLevel(logging.ERROR)
        # Log to 'app_startup_error.log' in the current directory
        file_handler = logging.FileHandler('app_startup_error.log')
        file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
        file_logger.addHandler(file_handler)
        
        file_logger.critical("Startup Failed: Import Error")
        file_logger.critical(traceback.format_exc())
        file_logger.critical(error_message)
    except Exception:
        # If logging fails (e.g. permissions), we silently ignore it as we already printed to stderr
        pass

    # 3. Attempt to use Tkinter to show a GUI popup (most user-friendly for .desktop launchers)
    try:
        import tkinter as tk
        from tkinter import messagebox
        
        # Initialize root but hide it immediately so only the messagebox appears
        root = tk.Tk()
        root.withdraw()
        
        # Show the error message
        messagebox.showerror(
            "Application Error", 
            f"Failed to start the application.\n\n{error_message}"
        )
        root.destroy()
    except ImportError:
        # Tkinter is not installed (common on some minimal Linux distros)
        pass
    except Exception:
        # Any other error with Tkinter (e.g. display connection issues)
        pass

    sys.exit(1)

logger = logging.getLogger(__name__)

def main():
    """
    Launch the Clipboard History Manager application.

    This function creates an instance of ClipboardApp, passing the system
    arguments to the underlying GTK application constructor, and runs the
    event loop.

    Returns:
        int: Exit status code (0 for success, 1 for failure).
    """
    try:
        # Create the application instance.
        # application_id is used for window grouping and D-Bus interaction.
        app = ClipboardApp()

        # Run the application. This enters the GTK main loop.
        # Passing None to app.run() allows GTK to handle sys.argv internally.
        # This resolves issues where sys.argv[0] (this script) might be
        # misinterpreted by argument parsers expecting specific flags.
        exit_status = app.run(None)

        # app.run() returns None on some exit paths (e.g. --version), ensure we return int 0.
        if exit_status is None:
            return 0
        return exit_status

    except KeyboardInterrupt:
        # Handle Ctrl+C gracefully
        logger.info("Application interrupted by user.")
        return 0
    except Exception as e:
        # Catch any unhandled exceptions during the startup or runtime
        # to prevent a messy crash and log the error.
        logger.critical(f"An unhandled error occurred: {e}", exc_info=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())