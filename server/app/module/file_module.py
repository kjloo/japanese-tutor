from app.gateway.storage.local_mining_storage_gateway import LocalMiningStorageGateway
from app.gateway.storage.mining_storage_gateway import MiningStorageGateway
from app.module.media_module import media_gateway
from app.module.paths_module import INPUT_DIR, MINING_OUTPUT_DIR

input_dir: str = str(INPUT_DIR)
output_dir: str = str(MINING_OUTPUT_DIR)

file_manager: MiningStorageGateway = LocalMiningStorageGateway(
    input_dir, output_dir, media_gateway
)


def get_mining_storage() -> MiningStorageGateway:
    return file_manager
