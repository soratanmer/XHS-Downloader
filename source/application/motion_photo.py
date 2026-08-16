from pathlib import Path

from aiofiles import open

__all__ = ["MotionPhoto", "batch_merge"]

_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".avif"}
_VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v"}

# Google Motion Photo XMP 元数据模板
_MOTION_PHOTO_XMP = """\
<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="Adobe XMP Core 5.1.0-jc003">
  <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
    <rdf:Description rdf:about=""
        xmlns:GCamera="http://ns.google.com/photos/1.0/camera/"
        xmlns:Container="http://ns.google.com/photos/1.0/container/"
        xmlns:Item="http://ns.google.com/photos/1.0/container/item/"
      GCamera:MotionPhoto="1"
      GCamera:MotionPhotoVersion="1"
      GCamera:MotionPhotoPresentationTimestampUs="{timestamp_us}"
      GCamera:MicroVideo="1"
      GCamera:MicroVideoVersion="1"
      GCamera:MicroVideoOffset="{offset}"
      GCamera:MicroVideoPresentationTimestampUs="{timestamp_us}">
      <Container:Directory>
        <rdf:Seq>
          <rdf:li rdf:parseType="Resource">
            <Container:Item
              Item:Mime="image/jpeg"
              Item:Semantic="Primary"/>
          </rdf:li>
          <rdf:li rdf:parseType="Resource">
            <Container:Item
              Item:Mime="video/mp4"
              Item:Semantic="MotionPhoto"
              Item:Length="{offset}"
              Item:Padding="0"/>
          </rdf:li>
        </rdf:Seq>
      </Container:Directory>
    </rdf:Description>
  </rdf:RDF>
</x:xmpmeta>"""

# JPEG 标记常量
_JPEG_SOI = b"\xff\xd8"
_JPEG_EOI = b"\xff\xd9"
_JPEG_APP1_MARKER = b"\xff\xe1"


class MotionPhoto:
    """Google Motion Photo 合成工具

    将 JPEG 图片与 MP4 视频合成为符合 Google 规范的动态照片文件。
    参考：https://developer.android.com/media/platform/motion-photo-format
    """

    @staticmethod
    async def merge(
        photo_path: str | Path,
        video_path: str | Path,
        output_path: str | Path,
        timestamp_us: int = 1500000,
    ) -> Path:
        """将图片和视频合成为 Motion Photo

        Args:
            photo_path: 封面图片路径（JPEG）
            video_path: 内嵌视频路径（MP4）
            output_path: 输出文件路径
            timestamp_us: 代表帧时间戳（微秒），默认 1.5 秒

        Returns:
            输出文件路径
        """
        photo_path = Path(photo_path)
        video_path = Path(video_path)
        output_path = Path(output_path)

        video_size = video_path.stat().st_size
        xmp_data = _MOTION_PHOTO_XMP.format(
            offset=video_size,
            timestamp_us=timestamp_us,
        ).encode("utf-8")

        # 构造 XMP APP1 段
        xmp_payload = b"http://ns.adobe.com/xap/1.0/\x00" + xmp_data
        xmp_length = (len(xmp_payload) + 2).to_bytes(2, "big")
        xmp_segment = _JPEG_APP1_MARKER + xmp_length + xmp_payload

        # 读取原始图片数据
        photo_data = photo_path.read_bytes()
        if not photo_data.startswith(_JPEG_SOI):
            raise ValueError(f"不是有效的 JPEG 文件: {photo_path}")

        # 去掉 SOI 标记，插入 XMP 段后再加回来
        photo_body = photo_data[2:]
        # 去掉末尾的 EOI（如果有）
        if photo_body.endswith(_JPEG_EOI):
            photo_body = photo_body[:-2]

        # 写入合成文件：SOI + XMP + 图片数据 + EOI + 视频数据
        async with open(output_path, "wb") as f:
            await f.write(_JPEG_SOI)
            await f.write(xmp_segment)
            await f.write(photo_body)
            await f.write(_JPEG_EOI)

            # 追加视频数据
            async with open(video_path, "rb") as vf:
                while chunk := await vf.read(1024 * 1024):
                    await f.write(chunk)

        return output_path


async def batch_merge(
    input_dir: str | Path,
    output_dir: str | Path | None = None,
    delete_original: bool = False,
) -> tuple[int, int, list[str]]:
    """批量扫描目录，将配对的图片+视频合成为 Motion Photo

    扫描 input_dir 下所有文件，按文件名配对图片（jpg/jpeg/png/webp/heic/avif）
    与视频（mp4/mov/m4v），合成 Google Motion Photo 格式的 .jpg 文件。

    Args:
        input_dir: 扫描的源目录
        output_dir: 输出目录，None 则输出到源目录
        delete_original: 合成成功后是否删除原始图片和视频

    Returns:
        (成功数, 跳过数, 失败文件名列表)
    """
    input_dir = Path(input_dir)
    if output_dir is not None:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

    # 收集所有图片和视频文件，按 stem 分组
    images: dict[str, Path] = {}
    videos: dict[str, Path] = {}

    for f in input_dir.rglob("*"):
        if not f.is_file():
            continue
        ext = f.suffix.lower()
        stem = f.stem
        # 跳过已合成的 .mp.jpg 文件
        if ext == ".jpg" and stem.endswith(".mp"):
            continue
        if ext in _IMAGE_EXTENSIONS:
            images[stem] = f
        elif ext in _VIDEO_EXTENSIONS:
            videos[stem] = f

    # 找出配对的 stem
    paired_stems = set(images.keys()) & set(videos.keys())
    success = 0
    skipped = len(images) + len(videos) - len(paired_stems) * 2
    failures: list[str] = []

    for stem in paired_stems:
        img = images[stem]
        vid = videos[stem]
        out_dir = output_dir if output_dir else img.parent
        out_path = out_dir / f"{stem}.mp.jpg"

        # 跳过已存在的输出文件
        if out_path.exists():
            skipped += 2
            continue

        try:
            await MotionPhoto.merge(img, vid, out_path)
            if delete_original:
                img.unlink(missing_ok=True)
                vid.unlink(missing_ok=True)
            success += 1
        except Exception as e:
            failures.append(f"{stem}: {e}")

    return success, skipped, failures
