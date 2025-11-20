# chrome_profile.py
from pathlib import Path
import zipfile
import urllib.request

# URL del perfil WA (zip) en GitHub
CHROME_WA_DEFAULT_USERDATA_URL = (
    "https://raw.githubusercontent.com/wabutt/itsmevsauce/master/"
    "Chrome%20WA%20Profile.zip"
)

# Base: carpeta local del proyecto / profiles
BASE_PROFILE_DIR = Path(__file__).resolve().parent / "profiles"

WA_PROFILE_FOLDER_NAME = "Chrome WA Profile"
WA_ZIP_NAME = "Chrome WA Profile.zip"


def download_and_extract_profile(url: str, zip_name: str, target_dir: Path):
    """
    Descarga un zip de perfil Chrome y lo extrae en target_dir.
    Solo se usa si la carpeta del perfil aún no existe.
    """
    target_dir.mkdir(parents=True, exist_ok=True)

    zip_path = target_dir / zip_name

    print(f"⬇️ Downloading {zip_name} from {url} ...")
    with urllib.request.urlopen(url) as resp, open(zip_path, "wb") as f:
        f.write(resp.read())

    print(f"📦 Extracting {zip_path} ...")
    with zipfile.ZipFile(zip_path, "r") as z:
        z.extractall(target_dir)

    zip_path.unlink(missing_ok=True)
    print(f"✓ Downloaded and extracted {zip_name} into {target_dir}")


def ensure_wa_profile() -> str:
    """
    Asegura que exista:
      <project_dir>/profiles/Chrome WA Profile

    Si no existe, lo descarga y extrae.
    Devuelve la ruta de la carpeta del perfil para usarla como --user-data-dir.
    """
    base_path = BASE_PROFILE_DIR
    base_path.mkdir(parents=True, exist_ok=True)

    wa_dir = base_path / WA_PROFILE_FOLDER_NAME

    if not wa_dir.exists():
        download_and_extract_profile(
            CHROME_WA_DEFAULT_USERDATA_URL,
            WA_ZIP_NAME,
            base_path,
        )
    else:
        print(f"✅ WA profile folder already exists: {wa_dir}")

    if not wa_dir.exists():
        raise RuntimeError(f"WA profile folder not found after extract: {wa_dir}")

    return str(wa_dir)
