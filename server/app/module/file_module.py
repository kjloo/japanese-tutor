from app.model.file_manager import FileManager
from app.module.paths_module import INPUT_DIR, MINING_OUTPUT_DIR

input_dir: str = str(INPUT_DIR)
output_dir: str = str(MINING_OUTPUT_DIR)

file_manager = FileManager(input_dir, output_dir)
