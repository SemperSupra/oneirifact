"""Rebuild the pinned age and garment assets used by all human demos."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from build_life_stage_basis import compile_basis
from build_wardrobe_assets import compile_assets


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--site', type=Path, default=Path('site'))
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    destination = args.site / 'human/data'
    with ThreadPoolExecutor(max_workers=2) as pool:
        age = pool.submit(compile_basis, args.cache / 'life-stage', destination, args.download)
        wardrobe = pool.submit(compile_assets, args.cache / 'wardrobe', args.site / 'morph/data/rig.json', destination, args.download)
        for name, future in [('life-stage', age), ('wardrobe', wardrobe)]:
            result = future.result()
            print('PINNED_HUMAN_ASSET_PASS', name, result['asset']['sha256'], flush=True)
