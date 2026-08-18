#!/usr/bin/env python3
"""Interactive demo: Enter to run one round, q to quit and release resources."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from models.config import load_config
from models.pipeline import InspectionPipeline, PipelineResult, QualificationThresholds

logger = logging.getLogger(__name__)


def print_result(result: PipelineResult) -> None:
    summary = result.to_dict()
    print(f"round_id={result.round_id}")
    print(f"overall_qualified={'OK' if result.overall_qualified else 'NG'}")
    print(
        f"capture={result.capture_elapsed_s:.3f}s "
        f"infer={result.infer_elapsed_s:.3f}s "
        f"images={summary['image_count']} "
        f"qualified={summary['qualified_count']}"
    )

    for item in result.images:
        status = "OK" if item.qualified else "NG"
        shape = item.image.shape if item.image is not None else None
        print(
            f"  [{item.camera_ip}] type={item.product_type} qualified={status} "
            f"shape={shape} detections={len(item.detections)}"
        )
        for detection in item.detections:
            print(
                f"    - {detection.class_name} conf={detection.confidence:.3f} "
                f"bbox={detection.bbox_xyxy}"
            )
        for reason in item.reject_reasons:
            print(f"    ! {reason}")


def test_demo() -> int:
    config = load_config()

    logging.basicConfig(
        level=logging.DEBUG if config.verbose else logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    thresholds = QualificationThresholds(
        vessel_length_cm=config.vessel_length_cm,
        vessel_height_cm=config.vessel_height_cm,
        fallback_cm_per_px=config.fallback_cm_per_px,
        gap_min_side_cm=config.gap_min_side_cm,
        crack_diagonal_cm=config.crack_diagonal_cm,
        wear_area_cm2=config.wear_area_cm2,
    )

    pipeline = InspectionPipeline(
        model_path=config.model_path,
        output_dir=config.output_dir,
        save_results=config.save_results,
        thresholds=thresholds,
        conf_thresh=config.conf_thresh,
        iou_thresh=config.iou_thresh,
        gpu_device_id=config.gpu_device_id,
        open_delay_s=config.open_delay_s,
        timeout_ms=config.timeout_ms,
        exposure_config_path=config.exposure_config_path,
    )

    exit_code = 0
    try:
        pipeline.initialize()
        print("Pipeline ready. Press Enter to capture/infer, 'q' to quit.")

        while True:
            try:
                user_input = input("> ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if user_input == "q":
                break
            if user_input != "":
                print("Press Enter to run, or 'q' to quit.")
                continue

            try:
                result = pipeline.run_on_flag(config.flag)
            except Exception as exc:
                logger.exception("%s", exc)
                exit_code = 1
                continue

            print_result(result)
            if not result.overall_qualified:
                exit_code = 2
    except Exception as exc:
        logger.exception("%s", exc)
        return 1
    finally:
        pipeline.release()

    return exit_code


if __name__ == "__main__":
    raise SystemExit(test_demo())
