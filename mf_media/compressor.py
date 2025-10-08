# %%

from PIL import Image
from moviepy import VideoFileClip
import os, datetime, subprocess
import pandas as pd
import logging

# Set up logger for this module
logger = logging.getLogger("mf_media.compressor")

# %%


class Compressor:
    image_extensions = [".jpg", ".jpeg", ".png"]
    video_extensions = [".mp4"]

    def __init__(self, path: str = None):
        self.path = path

    def compress_image(self, max_size: int = 1920):
        im = Image.open(self.path)
        width, height = im.size
        max_size_ = max(width, height)
        if max_size_ > max_size:
            compression = max_size / max_size_
            width_ = int(width * compression)
            height_ = int(height * compression)
            im = im.resize((width_, height_))
            im.save(self.path, optimize=True, quality=95)
            logger.info(f"Original: {width}x{height}.")
            logger.info(f"Compress: {width_}x{height_}.")

    def compress_video(self, max_size: int = 360):
        # Get video dimensions
        clip = VideoFileClip(self.path)
        width, height = clip.size
        clip.close()
        landscape = width > height
        compress = False
        if landscape:
            compress = height > max_size
        else:
            compress = width > max_size
        if compress:
            # Compress video with ffmpeg
            file_name, ext = os.path.splitext(self.path)
            input_path = self.path
            output_path = file_name + "_compressed" + ext
            logger.info(f"Input:  {input_path}.")
            logger.info(f"Original: {width}x{height}.")
            logger.info(f"Landscape: {landscape}.")
            if landscape:
                fmt = f"-1:{max_size}"
            else:
                fmt = f"{max_size}:-1"
            # ffmpeg_cmd = f"ffmpeg -i {input_path} -c:v libx264 -c:a copy -crf 20 -vf scale={fmt} {output_path}"
            ffmpeg_cmd = f"ffmpeg -i {input_path} -vf scale={fmt} {output_path}"
            # subprocess.call(ffmpeg_cmd, shell=False)
            subprocess.run(ffmpeg_cmd, shell=False, capture_output=True)
            logger.info(f"Output: {output_path}.")
            if os.path.exists(output_path):
                if os.path.getsize(output_path) > 0:
                    # Replace original with compressed video
                    os.remove(self.path)
                    os.rename(output_path, self.path)
                    # Get new video dimensions
                    clip = VideoFileClip(self.path)
                    width, height = clip.size
                    clip.close()
                    logger.info(f"Compressed: {width}x{height}.")
                else:
                    logger.error("Compression failed.")
                    os.remove(output_path)
            else:
                logger.error("Compression failed.")

    def compress(self, image_max_size: int = 1920, video_max_size: int = 360):
        ext = os.path.splitext(self.path)[1].lower()
        if ext in self.image_extensions:
            self.compress_image(max_size=image_max_size)
        elif ext in self.video_extensions:
            self.compress_video(max_size=video_max_size)
        else:
            logger.warning(f"File type not supported: {ext}")

    def compress_folder(
        self, folder: str, image_max_size: int = 1920, video_max_size: int = 360
    ):
        logger.info("=" * 60)
        logger.info("STARTING COMPRESSION")
        logger.info("=" * 60)

        logger.info(f"Processing folder: {folder}")
        t_1 = datetime.datetime.now()
        logger.info(f"Started at {t_1}")

        # Count files in source folder first
        total_images = 0
        total_videos = 0
        total_other = 0

        for root, _, files in os.walk(folder):
            for file_name in files:
                path = os.path.join(root, file_name)
                ext = os.path.splitext(path)[1].lower()
                if ext in self.image_extensions:
                    total_images += 1
                elif ext in self.video_extensions:
                    total_videos += 1
                else:
                    total_other += 1

        logger.info("=" * 50)
        logger.info("SOURCE FOLDER ANALYSIS")
        logger.info(f"Source folder: {folder}")
        logger.info(f"Images found: {total_images}")
        logger.info(f"Videos found: {total_videos}")
        logger.info(f"Total media files: {total_images + total_videos}")
        logger.info(f"Other files: {total_other}")
        logger.info("=" * 50)

        if total_images + total_videos == 0:
            logger.warning("No compressible media files found in source folder.")
            return None

        # Initialize processing counters
        df_data = []
        folder_size_before = 0
        folder_size_after = 0
        processed_images = 0
        processed_videos = 0
        failed_images = 0
        failed_videos = 0
        skipped_images = 0
        skipped_videos = 0
        failed_files = []

        logger.info("Processing files...")

        for root, _, files in os.walk(folder):
            for file_name in files:
                path = os.path.join(root, file_name)
                ext = os.path.splitext(path)[1].lower()

                # Only process supported file types
                if ext in self.image_extensions or ext in self.video_extensions:
                    try:
                        # Get file size before
                        file_size_before = os.path.getsize(path)
                        folder_size_before += file_size_before

                        # Store original dimensions for comparison
                        original_dimensions = None
                        if ext in self.image_extensions:
                            try:
                                im = Image.open(path)
                                original_dimensions = im.size
                                im.close()
                            except Exception:
                                pass
                        elif ext in self.video_extensions:
                            try:
                                clip = VideoFileClip(path)
                                original_dimensions = clip.size
                                clip.close()
                            except Exception:
                                pass

                        # Count and log progress
                        if ext in self.image_extensions:
                            processed_images += 1
                            logger.debug(
                                f"Processing image {processed_images}/{total_images}: {os.path.basename(path)}"
                            )
                        elif ext in self.video_extensions:
                            processed_videos += 1
                            logger.debug(
                                f"Processing video {processed_videos}/{total_videos}: {os.path.basename(path)}"
                            )

                        # Compress the file
                        self.path = path
                        try:
                            self.compress(image_max_size, video_max_size)
                            compression_successful = True
                        except Exception as e:
                            logger.error(f"Compression failed for {path}: {e}")
                            compression_successful = False
                            failed_files.append(path)
                            if ext in self.image_extensions:
                                failed_images += 1
                            else:
                                failed_videos += 1

                        # Get file size after
                        file_size_after = os.path.getsize(path)
                        folder_size_after += file_size_after

                        # Check if file was actually compressed
                        was_compressed = file_size_after < file_size_before
                        if not was_compressed and compression_successful:
                            if ext in self.image_extensions:
                                skipped_images += 1
                            else:
                                skipped_videos += 1

                        # Add to dataframe
                        df_data.append(
                            {
                                "path": path,
                                "file_type": ext,
                                "original_dimensions": (
                                    str(original_dimensions)
                                    if original_dimensions
                                    else "Unknown"
                                ),
                                "file_size_before_mb": file_size_before / 1024 / 1024,
                                "file_size_after_mb": file_size_after / 1024 / 1024,
                                "compressed_to_percent": (
                                    int(file_size_after / file_size_before * 100)
                                    if file_size_before > 0
                                    else 100
                                ),
                                "was_compressed": was_compressed,
                                "compression_successful": compression_successful,
                            }
                        )

                    except Exception as e:
                        logger.error(f"Error processing {path}: {e}")
                        failed_files.append(path)
                        if ext in self.image_extensions:
                            failed_images += 1
                        else:
                            failed_videos += 1

        # Calculate final statistics
        t_2 = datetime.datetime.now()

        # Generate comprehensive report
        logger.info("=" * 60)
        logger.info("COMPRESSION REPORT")
        logger.info("=" * 60)

        # Source folder summary
        logger.info("Source Folder Summary:")
        logger.info(f"  Total images found: {total_images}")
        logger.info(f"  Total videos found: {total_videos}")
        logger.info(f"  Total media files: {total_images + total_videos}")
        logger.info(f"  Other files: {total_other}")

        logger.info("")

        # Processing results
        successfully_processed_images = processed_images - failed_images
        successfully_processed_videos = processed_videos - failed_videos

        logger.info("Processing Results:")
        logger.info(
            f"  Images successfully processed: {successfully_processed_images}/{total_images}"
        )
        logger.info(
            f"  Videos successfully processed: {successfully_processed_videos}/{total_videos}"
        )
        logger.info(
            f"  Total files processed: {successfully_processed_images + successfully_processed_videos}/{total_images + total_videos}"
        )

        logger.info("")

        # Compression effectiveness
        actually_compressed_images = processed_images - skipped_images - failed_images
        actually_compressed_videos = processed_videos - skipped_videos - failed_videos

        logger.info("Compression Effectiveness:")
        logger.info(f"  Images actually compressed: {actually_compressed_images}")
        logger.info(f"  Videos actually compressed: {actually_compressed_videos}")
        logger.info(f"  Images skipped (already optimal): {skipped_images}")
        logger.info(f"  Videos skipped (already optimal): {skipped_videos}")

        logger.info("")

        # Failed files
        if failed_images > 0 or failed_videos > 0:
            logger.warning("Processing Failures:")
            logger.warning(f"  Images that could not be processed: {failed_images}")
            logger.warning(f"  Videos that could not be processed: {failed_videos}")
            logger.warning(f"  Total failed files: {failed_images + failed_videos}")

            if failed_files:
                logger.warning("Failed files list:")
                for failed_file in failed_files:
                    logger.warning(f"    - {failed_file}")
        else:
            logger.info("All media files were processed successfully!")

        logger.info("")

        # Size statistics
        logger.info("Size Statistics:")
        logger.info(f"  Folder size before: {folder_size_before/1024/1024:.2f} MB")
        logger.info(f"  Folder size after: {folder_size_after/1024/1024:.2f} MB")
        if folder_size_before > 0:
            compression_ratio = (folder_size_after / folder_size_before) * 100
            space_saved = (folder_size_before - folder_size_after) / 1024 / 1024
            logger.info(f"  Compression ratio: {compression_ratio:.1f}% of original")
            logger.info(f"  Space saved: {space_saved:.2f} MB")

        logger.info("")

        # Time statistics
        logger.info("Time Statistics:")
        logger.info(f"  Started at: {t_1}")
        logger.info(f"  Finished at: {t_2}")
        logger.info(f"  Duration: {t_2-t_1}")

        # Success rate
        if total_images + total_videos > 0:
            success_rate = (
                (successfully_processed_images + successfully_processed_videos)
                / (total_images + total_videos)
            ) * 100
            logger.info(f"  Success rate: {success_rate:.1f}%")

        logger.info("")

        # Save detailed reports
        try:
            report_path = os.path.join(folder, "compression_report.csv")
            df = pd.DataFrame(df_data)
            df.to_csv(report_path, index=False)
            logger.info(f"Detailed CSV report saved to: {report_path}")

            # Save text summary
            txt_path = os.path.join(folder, "compression_report.txt")
            with open(txt_path, "w") as f:
                f.write("COMPRESSION REPORT\\n")
                f.write("=" * 50 + "\\n\\n")
                f.write(f"Started at: {t_1}\\n")
                f.write(f"Finished at: {t_2}\\n")
                f.write(f"Duration: {t_2-t_1}\\n\\n")
                f.write(f"Source folder: {folder}\\n")
                f.write(f"Images found: {total_images}\\n")
                f.write(f"Videos found: {total_videos}\\n")
                f.write(f"Total media files: {total_images + total_videos}\\n\\n")
                f.write(
                    f"Images successfully processed: {successfully_processed_images}\\n"
                )
                f.write(
                    f"Videos successfully processed: {successfully_processed_videos}\\n"
                )
                f.write(f"Images that failed: {failed_images}\\n")
                f.write(f"Videos that failed: {failed_videos}\\n\\n")
                f.write(f"Folder size before: {folder_size_before/1024/1024:.2f} MB\\n")
                f.write(f"Folder size after: {folder_size_after/1024/1024:.2f} MB\\n")
                if folder_size_before > 0:
                    f.write(
                        f"Compression ratio: {(folder_size_after/folder_size_before)*100:.1f}% of original\\n"
                    )
                    f.write(
                        f"Space saved: {(folder_size_before - folder_size_after)/1024/1024:.2f} MB\\n"
                    )

            logger.info(f"Text summary saved to: {txt_path}")

        except Exception as e:
            logger.error(f"Could not save reports: {e}")

        logger.info("=" * 60)
        logger.info("COMPRESSION COMPLETE")
        logger.info("=" * 60)

        return df
