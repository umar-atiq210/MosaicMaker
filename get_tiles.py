# Downloads the free CIFAR-10 dataset (about 160 MB) and saves
# 6000 small photos in the "tiles" folder. Run it only once.
import os
import tarfile
import urllib.request
from PIL import Image

URL = "https://www.cs.toronto.edu/~kriz/cifar-10-binary.tar.gz"
ARCHIVE = "cifar10.tar.gz"
COUNT = 6000
RECORD = 1 + 32 * 32 * 3      # 1 label byte + red, green and blue values


def progress(blocks, block_size, total):
    done = min(blocks * block_size, total)
    print(f"\rDownloading: {done // 2**20} / {total // 2**20} MB", end="")


if not os.path.exists(ARCHIVE):
    urllib.request.urlretrieve(URL, ARCHIVE + ".part", progress)
    os.rename(ARCHIVE + ".part", ARCHIVE)
    print()

os.makedirs("tiles", exist_ok=True)
with tarfile.open(ARCHIVE) as tar:
    data = tar.extractfile("cifar-10-batches-bin/data_batch_1.bin").read()

for i in range(COUNT):
    rec = data[i * RECORD:(i + 1) * RECORD]
    channels = [Image.frombytes("L", (32, 32), rec[1 + c * 1024:1 + (c + 1) * 1024]) for c in range(3)]
    Image.merge("RGB", channels).save(f"tiles/tile_{i:05d}.png")

print("Done:", len(os.listdir("tiles")), "photos in tiles folder")
