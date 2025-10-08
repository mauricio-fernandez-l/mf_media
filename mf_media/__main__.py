# %% Import

import sys, os
import argparse
import logging

try:
    from tqdm import tqdm
except ImportError:  # pragma: no cover - optional dependency fallback
    tqdm = None

from .compressor import Compressor
from .routines import reorganize
from .utils import open_in_file_browser
from . import setup_logging, __version__

# Set up logger for this module
logger = logging.getLogger("mf_media.main")

# %%


def main():
    parser = argparse.ArgumentParser(
        description="""Program to reorganize or compress the images and videos in a folder. 
         
        Reorgnization is done with respect to the time metadata in the files. Files are organized in folders per year and per month.
        
        Compression is carried out for file with maximum size and for videos with maximum resolution.
        """,
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "-f",
        "--folder",
        help="Path to root folder to process. Use . for current folder.",
        default="C:/Users/Mauricio/Pictures",
    )
    parser.add_argument(
        "-r",
        "--reorganize",
        help="Reorganize images and videos in folder.",
        action="store_true",
    )
    parser.add_argument(
        "-ri",
        "--r_i_time_choice",
        help=(
            "Reorganize - Select metadata type: 0 = embedded metadata, 1 = date parsed from file name, "
            "2 = creation time on OS, 3 = modification time on OS."
        ),
        default=0,
        type=int,
    )
    parser.add_argument(
        "-c",
        "--compress",
        help="Compress images and videos in folder.",
        action="store_true",
    )
    parser.add_argument(
        "--merge-into-default",
        help=(
            "When using a non-zero time choice, merge the reorganized output into the default folder"
            " so results stay consolidated."
        ),
        action="store_true",
    )
    parser.add_argument(
        "--copy",
        help="Copy files into the reorganized folder instead of moving them.",
        action="store_true",
    )
    parser.add_argument(
        "--version",
        help="Show program version and exit.",
        action="store_true",
    )
    args = parser.parse_args()

    # Set up logging based on verbosity or other args if needed
    setup_logging()

    if args.version:
        print(f"MF Media Version {__version__}")
        return

    logger.info("MF Media Version %s", __version__)

    root = args.folder
    if not os.path.isdir(root):
        logger.error(f"Folder path {root} does not exist. Exit.")
        sys.exit(1)
    logger.info(f"Given root folder: {root}")

    if args.reorganize:
        logger.info("Reorganize images and videos.")
        logger.info(f"Time choice: {args.r_i_time_choice}")
        if args.copy:
            logger.info("Copy mode enabled: originals will remain in place.")
        progress_factory = None
        if tqdm is not None:

            def progress_factory(total):
                return tqdm(
                    total=total,
                    unit="file",
                    desc="Reorganizing",
                    dynamic_ncols=True,
                    leave=False,
                    disable=(total == 0 or not sys.stderr.isatty()),
                )

        reorganized_path = reorganize(
            root,
            args.r_i_time_choice,
            merge_into_default=args.merge_into_default,
            copy_files=args.copy,
            progress_factory=progress_factory,
        )
        if reorganized_path:
            logger.info(f"Opening: {reorganized_path}")
            if not open_in_file_browser(reorganized_path):
                logger.warning("Unable to open the reorganized folder automatically.")
        else:
            logger.warning("No reorganized folder to open.")
    elif args.compress:
        logger.info("Compress images and videos.")
        compressor = Compressor()
        compressor.compress_folder(root)
    else:
        logger.info("Nothing to do. Exit.")
        sys.exit(0)


# %%

if __name__ == "__main__":
    main()
