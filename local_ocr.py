import asyncio
import traceback


def _get_engine():
    from winsdk.windows.media.ocr import OcrEngine
    from winsdk.windows.globalization import Language

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        try:
            engine = OcrEngine.try_create_from_language(Language("en-US"))
        except Exception:
            engine = None
    return engine


def _decode(data):
    from winsdk.windows.graphics.imaging import BitmapDecoder
    from winsdk.windows.storage.streams import (
        InMemoryRandomAccessStream, DataWriter,
    )

    async def inner():
        stream = InMemoryRandomAccessStream()
        writer = DataWriter(stream.get_output_stream_at(0))
        writer.write_bytes(data)
        await writer.store_async()
        writer.detach_stream()
        stream.seek(0)
        decoder = await BitmapDecoder.create_async(stream)
        return await decoder.get_software_bitmap_async()

    return asyncio.run(inner())


def ocr_bytes(png_data: bytes) -> str:
    try:
        bitmap = _decode(png_data)
        if bitmap is None:
            return ""

        from winsdk.windows.media.ocr import OcrEngine
        engine = _get_engine()
        if engine is None:
            return ""

        result = _run_recognize(engine, bitmap)
        return (result.text or "").strip()
    except Exception as e:
        traceback.print_exc()
        return ""


def _run_recognize(engine, bitmap):
    async def inner():
        return await engine.recognize_async(bitmap)

    return asyncio.run(inner())