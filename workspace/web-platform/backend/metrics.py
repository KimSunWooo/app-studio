"""Measured GPU samples only. Missing hardware/provider data stays unavailable."""
import asyncio
import csv
import io
import shutil


async def gpu_sample():
    executable = shutil.which('nvidia-smi')
    if not executable:
        return None, 'nvidia-smi is not installed; GPU/VRAM unavailable'
    try:
        process = await asyncio.create_subprocess_exec(executable, '--query-gpu=index,name,memory.used,memory.total,utilization.gpu',
                                                        '--format=csv,noheader,nounits', stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    except OSError:
        return None, 'nvidia-smi is installed but cannot be executed'
    try:
        data, _ = await asyncio.wait_for(process.communicate(), 3)
        if process.returncode or len(data) > 64000:
            return None, 'nvidia-smi failed or returned an oversized response'
        rows = []
        for values in csv.reader(io.StringIO(data.decode(errors='replace'))):
            if len(values) != 5 or len(rows) >= 32:
                return None, 'Unsupported nvidia-smi response'
            rows.append(dict(index=int(values[0]), name=values[1].strip(), memory_used_mb=float(values[2]),
                             memory_total_mb=float(values[3]), utilization_percent=float(values[4])))
        return rows or None, None if rows else 'No NVIDIA GPUs reported'
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        return None, 'GPU measurement timed out'
    except (ValueError, OSError):
        return None, 'GPU fields unavailable or unsupported'
