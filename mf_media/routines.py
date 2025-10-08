# %% Import

import os, shutil, pathlib, datetime, re
import logging

from PIL import Image
from PIL.ExifTags import TAGS

from hachoir.metadata import extractMetadata
from hachoir.parser import createParser

# Set up logger for this module
logger = logging.getLogger("mf_media.routines")

# %% Processable files

ext_list_im = [".jpg", ".JPG", ".jpeg", ".JPEG", ".png", ".PNG"]
ext_list_vid = [".mp4", ".MOV"]

# %% File type


def is_file_processable(path):
    ext = os.path.splitext(path)[-1]
    return ext in ext_list_im or ext in ext_list_vid


def get_file_type(path):
    ext = os.path.splitext(path)[-1]
    if ext in ext_list_im:
        file_type = 0
    elif ext in ext_list_vid:
        file_type = 1
    else:
        # File extension not in the processable types
        file_type = -1
    if file_type >= 0:
        return file_type
    else:
        raise Exception("File type not contained in processable types.")


# %% Time and date


def get_mtime(path):
    return pathlib.Path(path).stat().st_mtime


def get_ctime(path):
    return pathlib.Path(path).stat().st_ctime


def time_to_date(time):
    # Time in seconds since 1970-01-01 01:00:00
    return str(datetime.datetime.fromtimestamp(int(time)))


def date_to_time(date):
    patterns = ["%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H_%M_%S"]
    time = -1
    for pattern in patterns:
        try:
            time = datetime.datetime.strptime(date, pattern).timestamp()
        except:
            pass
    if time > 0:
        return time
    else:
        raise Exception("DATE: No matching date pattern found.")


def _safe_datetime(year, month, day, hour=0, minute=0, second=0):
    try:
        return datetime.datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None


def _valid_year(year):
    return 1900 <= year <= 2100


def _parse_time_tokens(tokens):
    if not tokens:
        return 0, 0, 0, 0
    first = tokens[0]
    # hhmmss as single token
    if len(first) == 6:
        hour, minute, second = int(first[0:2]), int(first[2:4]), int(first[4:6])
        if 0 <= hour < 24 and 0 <= minute < 60 and 0 <= second < 60:
            return hour, minute, second, 1
        return 0, 0, 0, 0
    # hh mm ss as separate tokens
    if len(first) == 2:
        hour = int(first)
        if not (0 <= hour < 24):
            return 0, 0, 0, 0
        consumed = 1
        minute = 0
        second = 0
        if len(tokens) > 1 and len(tokens[1]) == 2:
            minute = int(tokens[1])
            if not (0 <= minute < 60):
                return 0, 0, 0, 0
            consumed += 1
            if len(tokens) > 2 and len(tokens[2]) == 2:
                second = int(tokens[2])
                if not (0 <= second < 60):
                    return 0, 0, 0, 0
                consumed += 1
        return hour, minute, second, consumed
    return 0, 0, 0, 0


def _parse_compact_datetime(token):
    if len(token) not in (12, 14):
        return None
    year = int(token[0:4])
    if not _valid_year(year):
        return None
    month = int(token[4:6])
    day = int(token[6:8])
    if len(token) == 12:
        hour, minute, second = int(token[8:10]), int(token[10:12]), 0
    else:
        hour, minute, second = int(token[8:10]), int(token[10:12]), int(token[12:14])
    if not (
        1 <= month <= 12
        and 1 <= day <= 31
        and 0 <= hour < 24
        and 0 <= minute < 60
        and 0 <= second < 60
    ):
        return None
    return _safe_datetime(year, month, day, hour, minute, second)


def _parse_compact_date(tokens, index):
    token = tokens[index]
    if len(token) != 8:
        return None
    year = int(token[0:4])
    if not _valid_year(year):
        return None
    month = int(token[4:6])
    day = int(token[6:8])
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    hour = minute = second = 0
    if index + 1 < len(tokens):
        hour, minute, second, _ = _parse_time_tokens(tokens[index + 1 :])
    return _safe_datetime(year, month, day, hour, minute, second)


def _parse_split_date(tokens, index):
    year_token, month_token, day_token = tokens[index : index + 3]
    if not (len(year_token) == 4 and len(month_token) == 2 and len(day_token) == 2):
        return None
    year, month, day = int(year_token), int(month_token), int(day_token)
    if not (_valid_year(year) and 1 <= month <= 12 and 1 <= day <= 31):
        return None
    hour = minute = second = 0
    if index + 3 < len(tokens):
        hour, minute, second, _ = _parse_time_tokens(tokens[index + 3 :])
    return _safe_datetime(year, month, day, hour, minute, second)


def _parse_whatsapp_pattern(basename):
    match = re.search(r"img[-_]?(\d{8})[-_]?wa(\d+)", basename, re.IGNORECASE)
    if not match:
        return None
    date_digits, wa_seq = match.groups()
    year = int(date_digits[0:4])
    month = int(date_digits[4:6])
    day = int(date_digits[6:8])
    base_dt = _safe_datetime(year, month, day)
    if not base_dt:
        return None
    try:
        value = int(wa_seq)
    except ValueError:
        return base_dt
    value %= 86400
    return base_dt + datetime.timedelta(seconds=value)


def _is_whatsapp_basename(basename):
    return bool(re.search(r"img[-_]?(\d{8})[-_]?wa\d+", basename, re.IGNORECASE))


def parse_datetime_from_basename(basename):
    wa_dt = _parse_whatsapp_pattern(basename)
    if wa_dt:
        return wa_dt
    tokens = [token for token in re.split(r"\D+", basename) if token]
    if not tokens:
        return None
    # Prefer patterns containing date + time in a single token
    for token in tokens:
        dt = _parse_compact_datetime(token)
        if dt:
            return dt
    # Patterns like YYYYMMDD
    for idx in range(len(tokens)):
        dt = _parse_compact_date(tokens, idx)
        if dt:
            return dt
    # Patterns like YYYY-MM-DD
    for idx in range(len(tokens) - 2):
        dt = _parse_split_date(tokens, idx)
        if dt:
            return dt
    return None


def get_time_from_name(path):
    basename = pathlib.Path(path).stem
    dt = parse_datetime_from_basename(basename)
    if dt:
        return dt.timestamp()
    raise Exception("FILENAME: Could not infer date from file name.")


# %% Get date


def get_date(path, i_time_choice=0):
    file_type = get_file_type(path)
    if file_type == 0:
        date = get_date_im(path, i_time_choice)
    else:
        date = get_date_vid(path, i_time_choice)
    return date


# %% Get date - images


def get_date_im(path, i_time_choice=0):
    if i_time_choice == 0:
        time = get_dttime_im(path)
    elif i_time_choice == 1:
        time = get_time_from_name(path)
        date_str = time_to_date(time)
        if _is_whatsapp_basename(pathlib.Path(path).stem):
            date_str = f"{date_str} WA"
        return date_str
    elif i_time_choice == 2:
        time = get_ctime(path)
    elif i_time_choice == 3:
        time = get_mtime(path)
    else:
        raise ValueError("Unsupported time choice for images.")
    return time_to_date(time)


def get_date_PIL(path, info=False):
    image = Image.open(path)
    exifdata = image.getexif()
    if info:
        for tag_id in exifdata:
            tag = TAGS.get(tag_id, tag_id)
            data = exifdata.get(tag_id)
            if isinstance(data, bytes):
                data = data.decode()
            logger.debug(f"{tag:25}: {data}")
    date_str = exifdata.get(306)  # 306 = DateTime
    if date_str == None:
        date_str = exifdata.get(36867)  # 36867 = DateTimeOriginal
    if date_str == None:
        raise Exception("IMAGE: No DateTime or DateTimeOriginal in image.")
    else:
        return date_str


def get_dttime_im(path):
    date = get_date_PIL(path)
    time = date_to_time(date)
    return time


# %% Get date - videos


def get_date_vid(path, i_time_choice=0):
    if i_time_choice == 0:
        time = get_ctime_vid(path)
    elif i_time_choice == 1:
        time = get_time_from_name(path)
        date_str = time_to_date(time)
        if _is_whatsapp_basename(pathlib.Path(path).stem):
            date_str = f"{date_str} WA"
        return date_str
    elif i_time_choice == 2:
        time = get_ctime(path)
    elif i_time_choice == 3:
        time = get_mtime(path)
    else:
        raise ValueError("Unsupported time choice for videos.")
    return time_to_date(time)


def get_ctime_vid(path):
    date_str = get_ctime_str_vid(path)
    ctime_vid = date_to_time(date_str)
    return ctime_vid


def get_ctime_str_vid(path: str) -> str:
    parser = createParser(path)
    with parser:
        metadata = extractMetadata(parser)

    creation = metadata.get("creation_date")
    if isinstance(creation, str):
        creation = datetime.datetime.fromisoformat(creation)
    if creation.tzinfo is None:
        creation = creation.replace(tzinfo=datetime.timezone.utc)

    duration = metadata.get("duration")
    if duration is not None:
        creation = creation - duration

    creation_local = creation.astimezone().replace(tzinfo=None)
    return creation_local.strftime("%Y-%m-%d %H:%M:%S")


# %%


def get_exts(root):
    exts = []
    for folder, subfolders, files in os.walk(root):
        for file in files:
            ext = file.split(".")[-1]
            exts.append(f".{ext}")
    return set(exts)


def count_media_files(root):
    """
    Count images and videos in a folder.

    Parameters
    ----------
    root : str
        Path to the folder to analyze

    Returns
    -------
    dict
        Dictionary with counts: {'images': int, 'videos': int, 'total': int, 'other': int}
    """
    image_count = 0
    video_count = 0
    other_count = 0

    for folder, subfolders, files in os.walk(root):
        for file in files:
            path = os.path.join(folder, file)
            ext = os.path.splitext(path)[-1]

            if ext in ext_list_im:
                image_count += 1
            elif ext in ext_list_vid:
                video_count += 1
            else:
                other_count += 1

    return {
        "images": image_count,
        "videos": video_count,
        "total": image_count + video_count,
        "other": other_count,
    }


# %% Utilities for reorganize


def rename_move(root_new, path, i_time_choice=0, root=None, copy_files=False):
    """
    Move or copy and rename a file to the reorganized folder structure.

    Parameters
    ----------
    root_new : str
        Path to the reorganized root folder.
    path : str
        Path to the source file to move/copy.
    i_time_choice : int, optional
        Time selection strategy passed through to `get_date`.
    root : str, optional
        Original root folder used to compute relative paths for logging.
    copy_files : bool, optional
        When True, copy files instead of moving them. Original files remain in place.

    Returns
    -------
    bool
        True if successful, False if failed
    """
    if root:
        try:
            display_path = os.path.relpath(path, root)
        except ValueError:
            display_path = path
    else:
        display_path = path
    try:
        date = get_date(path, i_time_choice).replace(":", "_")
        year = date[:4]
        month = date[5:7]
        ext = os.path.splitext(path)[1]
        name_new = f"{date}"
        src = path
        folder_new = os.path.join(root_new, year, month)
        if not os.path.isdir(folder_new):
            os.makedirs(folder_new)
        dst = os.path.join(folder_new, f"{name_new}{ext}")
        # Rename with higher counter if necessary
        counter = 0
        while os.path.isfile(dst):
            if counter == 0:
                counter = 1
                name_new = f"{date} 1"
            else:
                counter += 1
                name_new = f"{date} {counter}"
            dst = os.path.join(folder_new, f"{name_new}{ext}")
        # Transfer file
        if copy_files:
            shutil.copy2(src, dst)
        else:
            shutil.move(src, dst)
        try:
            display_dst = os.path.relpath(dst, root_new)
        except ValueError:
            display_dst = dst
        action = "Copied" if copy_files else "Moved"
        logger.debug(f"{action} {display_path} to {display_dst}")
        return True
    except Exception as e:
        logger.debug(f"Error processing file {display_path}")
        logger.debug(e)
        return False


def _unique_destination_path(dst_dir, filename):
    base, ext = os.path.splitext(filename)
    candidate = os.path.join(dst_dir, filename)
    conflict = False
    counter = 1
    while os.path.exists(candidate):
        conflict = True
        candidate = os.path.join(dst_dir, f"{base} {counter}{ext}")
        counter += 1
    return candidate, conflict


def merge_reorganized_results(src_root, dst_root):
    os.makedirs(dst_root, exist_ok=True)
    files_copied = 0
    conflicts = 0
    for dirpath, dirnames, filenames in os.walk(src_root):
        rel = os.path.relpath(dirpath, src_root)
        if rel == ".":
            target_dir = dst_root
        else:
            target_dir = os.path.join(dst_root, rel)
        os.makedirs(target_dir, exist_ok=True)
        for filename in filenames:
            src_file = os.path.join(dirpath, filename)
            dst_file, conflict = _unique_destination_path(target_dir, filename)
            if conflict:
                conflicts += 1
            shutil.copy2(src_file, dst_file)
            files_copied += 1
            logger.debug(f"Merged file {src_file} -> {dst_file}")
    return {"copied": files_copied, "conflicts": conflicts}


def collect_processable_files(root, remove_temp=True):
    processable = []
    removed_temp = 0
    for folder, _, files in os.walk(root):
        for file in files:
            path = os.path.join(folder, file)
            if "._" in file:
                if remove_temp:
                    logger.debug(f"Removing temporary file: {file} from {folder}")
                    try:
                        os.remove(path)
                        removed_temp += 1
                    except Exception as e:
                        logger.warning(f"Could not remove temporary file {path}: {e}")
                    continue
                else:
                    logger.debug(f"Skipping temporary file: {file} from {folder}")
                    continue
            if is_file_processable(path):
                processable.append(path)
    return processable, removed_temp


def get_size(start_path="."):
    total_size = 0
    for dirpath, dirnames, filenames in os.walk(start_path):
        for f in filenames:
            fp = os.path.join(dirpath, f)
            # skip if it is symbolic link
            if not os.path.islink(fp):
                total_size += os.path.getsize(fp)
    return total_size


def delete_empty_folders(root):
    check = True
    counter = 0
    deleted_1 = 0
    deleted_2 = 0
    while check:
        counter += 1
        for folder, subfolders, files in os.walk(root):
            if len(subfolders) == 0 and len(files) == 0:
                shutil.rmtree(folder)
                deleted_2 += 1
        if deleted_1 == deleted_2:
            check = False
        else:
            deleted_1 = deleted_2 + 0
    logger.info(f"Number of starts from root: {counter}")
    logger.info(f"Number of deleted empty folders: {deleted_2}")


# %% Main routine: reorganize root


def reorganize(
    root,
    i_time_choice=0,
    merge_into_default=False,
    copy_files=False,
    progress_factory=None,
):
    """
    Reorganizes the given root folder. A root_reorganized folder is created.
    In this new folder, all image and video files (which can be processed)
    will be reorganized by year/month/date.ext.

    Parameters
    ----------
    root : string
        Absolute path to root folder.

    i_time_choice : integer
        0 = embedded metadata (EXIF/Video creation date)
        1 = date parsed from file name pattern
        2 = creation time on OS
        3 = modification time on OS

    merge_into_default : bool, optional
        When True and `i_time_choice` is greater than 0, merge the generated
        reorganized folder into the default (choice 0) folder so results are
        consolidated. The temporary alternate folder is removed after the merge completes.
    copy_files : bool, optional
        When True, copy media into the reorganized folder instead of moving them.
        The original root folder remains unchanged.
    progress_factory : callable, optional
        A callable receiving the total number of files to process. It must return
        an object exposing ``update(increment)`` and optional ``close()`` methods.
        Used to surface progress information to CLI or GUI front-ends.

    Returns
    -------
    str or None
        Path to reorganized folder if successful, None otherwise.
    """
    logger.info("=" * 60)
    logger.info("STARTING REORGANIZATION")
    logger.info("=" * 60)
    t_1 = datetime.datetime.now()
    logger.info(f"Start: {t_1.strftime('%Y-%m-%d %H:%M:%S')}")

    # Initialize counters and tracking
    root = os.path.abspath(root)
    root_default = f"{root}_reorganized"
    if i_time_choice > 0:
        root_new = f"{root}_reorganized_{i_time_choice}"
    else:
        root_new = root_default

    # Count files in source folder
    logger.info("Analyzing source folder...")
    source_counts = count_media_files(root)

    logger.info("=" * 50)
    logger.info("SOURCE FOLDER ANALYSIS")
    logger.info(f"Source folder: {root}")
    logger.info(f"Images found: {source_counts['images']}")
    logger.info(f"Videos found: {source_counts['videos']}")
    logger.info(f"Total media files: {source_counts['total']}")
    logger.info(f"Other files: {source_counts['other']}")
    logger.info("=" * 50)

    if source_counts["total"] == 0:
        logger.warning("No processable media files found in source folder.")
        return None

    # Process files
    logger.info("Processing files...")
    if copy_files:
        logger.info(
            "Copy mode active: media will be duplicated into the reorganized folder."
        )

    remove_temp = not copy_files
    processable_files, removed_temp_files = collect_processable_files(
        root, remove_temp=remove_temp
    )
    processable_files.sort()
    total_files = len(processable_files)
    logger.info(f"Processable media files queued: {total_files}")

    progress = None
    progress_failed = False
    if progress_factory:
        try:
            progress = progress_factory(total_files)
        except Exception as exc:
            logger.warning(f"Could not initialize progress reporting: {exc}")
            progress = None

    # Counters for processing results
    processed_images = 0
    processed_videos = 0
    failed_images = 0
    failed_videos = 0

    # Lists to track failed files for detailed reporting
    failed_files = []

    try:
        for path in processable_files:
            ext = os.path.splitext(path)[-1]
            is_image = ext in ext_list_im
            is_video = ext in ext_list_vid

            success = rename_move(
                root_new, path, i_time_choice, root, copy_files=copy_files
            )

            if success:
                if is_image:
                    processed_images += 1
                elif is_video:
                    processed_videos += 1
                logger.debug(f"Successfully processed: {os.path.basename(path)}")
            else:
                if is_image:
                    failed_images += 1
                elif is_video:
                    failed_videos += 1
                failed_files.append(path)

            if progress and not progress_failed:
                try:
                    progress.update(1)
                except Exception as exc:
                    logger.debug(f"Progress update failed: {exc}")
                    progress_failed = True
    finally:
        if progress and hasattr(progress, "close"):
            try:
                progress.close()
            except Exception as exc:
                logger.debug(f"Progress close failed: {exc}")

    # Clean up original folder
    logger.info("=" * 50)
    logger.info("CLEANUP")
    size = get_size(root)
    logger.info(f"Root folder size after processing: {size} bytes")

    if copy_files:
        logger.info("Copy mode enabled; original folder has been preserved.")
        if not remove_temp:
            logger.info(
                "Temporary helper files (e.g., '._') were left untouched to keep the source unchanged."
            )
    else:
        if size == 0:
            logger.info("Root folder is now empty. Deleting.")
            try:
                shutil.rmtree(root)
                logger.info("Original folder deleted successfully.")
            except Exception as e:
                logger.error(f"Could not delete original folder: {e}")
        else:
            logger.info("Root folder is NOT empty.")
            logger.info("Deleting empty folders...")
            delete_empty_folders(root)
            logger.warning("Some files remain in the original folder.")
            logger.info("Remaining file types:")
            remaining_exts = get_exts(root)
            for ext in sorted(remaining_exts):
                logger.info(f"  {ext}")

    # Optionally merge results into default folder
    primary_root = root_new
    merged_into_default = False
    merge_stats = None
    secondary_folder_removed = False
    if merge_into_default and i_time_choice != 0:
        if os.path.isdir(root_new):
            logger.info(
                f"Merging results from {root_new} into default folder {root_default}"
            )
            merge_stats = merge_reorganized_results(root_new, root_default)
            merged_into_default = True
            primary_root = root_default
            logger.info(f"Merged {merge_stats['copied']} files into {root_default}.")
            if merge_stats["conflicts"] > 0:
                logger.info(
                    f"Resolved {merge_stats['conflicts']} name conflicts while merging."
                )
            try:
                shutil.rmtree(root_new)
                secondary_folder_removed = True
                logger.info(f"Removed temporary folder {root_new} after merge.")
            except Exception as exc:
                logger.warning(f"Could not remove temporary folder {root_new}: {exc}")
        else:
            logger.warning(
                "Requested merge into default folder, but reorganized folder does not exist."
            )

    # Count files in reorganized folder
    reorganized_counts = {"images": 0, "videos": 0, "total": 0}
    if os.path.isdir(primary_root):
        reorganized_counts = count_media_files(primary_root)

    # Generate comprehensive report
    logger.info("=" * 60)
    logger.info("REORGANIZATION REPORT")
    logger.info("=" * 60)

    # Source folder summary
    logger.info(
        f"Root folder: {source_counts['total']} (images {source_counts['images']}, videos {source_counts['videos']})"
    )
    logger.info(f"Other files: {source_counts['other']}")

    # Processed files
    logger.info(
        f"Processed: {processed_images + processed_videos} (images {processed_images}, videos {processed_videos})"
    )
    processing_rate = (
        (processed_images + processed_videos) / source_counts["total"]
    ) * 100
    logger.info(f"Processing rate: {processing_rate:.1f}%")

    # Failed files
    if failed_images > 0 or failed_videos > 0:
        logger.info(
            f"Failures: {failed_images + failed_videos} (images {failed_images}, videos {failed_videos})"
        )
    else:
        logger.info("All media files were processed successfully!")

    # Reorganized folder summary
    if os.path.isdir(primary_root):
        logger.info(
            f"Reorganized: {reorganized_counts['total']} (images {reorganized_counts['images']}, videos {reorganized_counts['videos']})"
        )
        if merged_into_default:
            logger.info(f"Primary results folder: {primary_root}")
            if not secondary_folder_removed:
                logger.info(f"Secondary folder retained at: {root_new}")
        else:
            logger.info(f"Reorganized folder: {primary_root}")
        reorganized_path = primary_root
    else:
        logger.error("No reorganized folder was created.")
        reorganized_path = None

    # Additional statistics
    if removed_temp_files > 0:
        logger.info(f"Temporary files removed: {removed_temp_files}")

    if merged_into_default and merge_stats:
        if secondary_folder_removed:
            logger.info(
                "Results merged into the default reorganized folder and the temporary folder was removed."
            )
        else:
            logger.info(
                "Results merged into the default reorganized folder for convenience."
            )

    logger.info("=" * 60)
    logger.info("REORGANIZATION COMPLETE")
    logger.info("=" * 60)
    t_2 = datetime.datetime.now()
    logger.info(f"End: {t_2.strftime('%Y-%m-%d %H:%M:%S')}")
    duration = t_2 - t_1
    logger.info(f"Duration: {str(duration)}")

    return reorganized_path
