"""Regression checks for the patched Flow transport and dashboard feedback."""

import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ReleaseRegressionTests(unittest.TestCase):
    def test_ip_filter_error_explains_protected_content_rejection(self) -> None:
        dashboard = (ROOT / "src" / "static" / "dashboard.html").read_text(
            encoding="utf-8"
        )
        function_start = dashboard.index("function friendlyError")
        function_end = dashboard.index("function renderError", function_start)
        function_source = dashboard[function_start:function_end]
        result = subprocess.run(
            [
                "node",
                "-e",
                function_source
                + "\nprocess.stdout.write(friendlyError("
                + "'GENERATION_FAILED', "
                + '"rpc error: (\'PUBLIC_ERROR_IMAGE_OUTPUT_IP_FILTER\',) '
                + 'on an image submit; not resent"));',
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(
            result.stdout,
            "Google отклонил запрос из-за возможного использования защищённого "
            "персонажа, бренда или франшизы. Уберите известное название и опишите "
            "оригинальный образ своими словами.",
        )

    def test_gflow_0119_uses_minimal_container_patch(self) -> None:
        patch_source = (ROOT / "scripts" / "patch_gflow_container.py").read_text(
            encoding="utf-8"
        )
        requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn('EXPECTED_VERSION = "0.119.0"', patch_source)
        self.assertIn("gflow-cli==0.119.0", requirements)
        self.assertIn("playwright==1.66.0", requirements)
        self.assertIn('"--no-sandbox"', patch_source)
        self.assertIn('"image timeout grid recovery"', patch_source)
        self.assertIn("images = await _recover_images(page, request, baseline)", patch_source)
        self.assertIn("no exact result set appeared in the project grid", patch_source)
        self.assertNotIn("maseQ media-id parser", patch_source)
        self.assertNotIn("migrated_composer.py", patch_source)

    def test_image_models_come_from_runtime_catalog(self) -> None:
        catalog = (ROOT / "src" / "services" / "gflow_model_catalog.py").read_text(
            encoding="utf-8"
        )
        routes = (ROOT / "src" / "api" / "routes.py").read_text(encoding="utf-8")
        schemas = (ROOT / "src" / "api" / "schemas.py").read_text(encoding="utf-8")
        dashboard = (ROOT / "src" / "static" / "dashboard.html").read_text(
            encoding="utf-8"
        )
        provider = (
            ROOT / "src" / "services" / "providers" / "gflow_image_provider.py"
        ).read_text(encoding="utf-8")
        self.assertIn('"models",', catalog)
        self.assertIn('"list",', catalog)
        self.assertIn('"--json",', catalog)
        self.assertIn('"id": "nano3"', catalog)
        self.assertIn("get_gflow_model_catalog", routes)
        self.assertIn("find_image_model", routes)
        self.assertIn("image_models: list[dict[str, Any]]", schemas)
        self.assertNotIn('self.model not in ("nano2"', schemas)
        self.assertIn("async function loadModelCatalog()", dashboard)
        self.assertIn("data.imageModels", dashboard)
        self.assertIn("_imageModelRefCap", dashboard)
        self.assertIn("automation_aspects", catalog)
        self.assertIn('"--transport",', provider)
        self.assertIn('"direct_http",', provider)

    def test_generation_form_shows_immediate_submission_progress(self) -> None:
        dashboard = (ROOT / "src" / "static" / "dashboard.html").read_text(
            encoding="utf-8"
        )
        self.assertIn("submit.classList.add('is-submitting')", dashboard)
        self.assertIn("Загружаем референсы", dashboard)
        self.assertIn("Задание принято — запускаем Flow", dashboard)
        self.assertIn("submit.classList.remove('is-submitting')", dashboard)

    def test_recent_image_task_has_whole_task_delete_action(self) -> None:
        dashboard = (ROOT / "src" / "static" / "dashboard.html").read_text(
            encoding="utf-8"
        )
        self.assertIn("async function deleteImageTask(imageId, button)", dashboard)
        self.assertIn("Удалить задание", dashboard)
        self.assertIn("method: 'DELETE'", dashboard)
        self.assertIn("Дождитесь завершения генерации", dashboard)
        self.assertIn("_actionInFlight = true", dashboard)
        self.assertIn("_lastImageRenderSignature = null", dashboard)
        self.assertNotIn("button.dataset.confirmDelete", dashboard)
        self.assertNotIn("Нажмите ещё раз для удаления", dashboard)

    def test_unchanged_poll_does_not_replace_image_cards(self) -> None:
        dashboard = (ROOT / "src" / "static" / "dashboard.html").read_text(
            encoding="utf-8"
        )
        self.assertIn("imageRenderSignature !== _lastImageRenderSignature", dashboard)
        self.assertIn("_lastImageRenderSignature = imageRenderSignature", dashboard)

    def test_recent_images_are_loaded_ten_at_a_time(self) -> None:
        dashboard = (ROOT / "src" / "static" / "dashboard.html").read_text(
            encoding="utf-8"
        )
        routes = (ROOT / "src" / "api" / "routes.py").read_text(encoding="utf-8")
        self.assertIn("let _imageDisplayLimit = 10", dashboard)
        self.assertIn("_imageDisplayLimit += 10", dashboard)
        self.assertIn("Загрузить ещё 10", dashboard)
        self.assertIn("async def get_dashboard_data(image_limit: int = 10)", routes)
        self.assertIn('"recent_images_has_more"', routes)

    def test_default_result_retention_is_sixty_days(self) -> None:
        config_source = (ROOT / "src" / "core" / "config.py").read_text(
            encoding="utf-8"
        )
        example = (ROOT / "config" / "setting.example.toml").read_text(
            encoding="utf-8"
        )
        self.assertIn('self.get("cleanup", "max_age_days", 60)', config_source)
        self.assertIn("max_age_days = 60", example)

    def test_video_cleanup_uses_supported_model_conversion(self) -> None:
        database = (ROOT / "src" / "core" / "database.py").read_text(
            encoding="utf-8"
        )
        main = (ROOT / "src" / "main.py").read_text(encoding="utf-8")
        self.assertNotIn("VideoDB.from_row", database)
        self.assertIn("VideoDB(**dict(row))", database)
        self.assertIn("Video cleanup failed; continuing with images", main)

    def test_duplicate_image_results_are_filtered_at_save_and_response(self) -> None:
        provider = (
            ROOT / "src" / "services" / "providers" / "gflow_image_provider.py"
        ).read_text(encoding="utf-8")
        routes = (ROOT / "src" / "api" / "routes.py").read_text(encoding="utf-8")
        self.assertIn("seen_media_names", provider)
        self.assertIn("seen_hashes", provider)
        self.assertIn("Ignored duplicate result", provider)
        self.assertIn("seen_storage_keys", routes)
        self.assertIn("content_hash in seen_hashes", routes)

    def test_image_task_deletion_removes_every_owned_artifact_before_database_row(self) -> None:
        cleanup = (ROOT / "src" / "services" / "image_cleanup.py").read_text(
            encoding="utf-8"
        )
        routes = (ROOT / "src" / "api" / "routes.py").read_text(encoding="utf-8")
        provider = (
            ROOT / "src" / "services" / "providers" / "gflow_image_provider.py"
        ).read_text(encoding="utf-8")
        self.assertIn('delete_prefix(f"images/{image_id}")', cleanup)
        self.assertIn('delete_prefix(f"references/{image_id}")', cleanup)
        self.assertIn('TMP_DIR / "gflow_images" / image_id', cleanup)
        self.assertLess(
            routes.index("removed = await delete_image_artifacts(image_id)"),
            routes.index("deleted_rows = await db.delete_image_task(image_id)"),
        )
        self.assertIn("Нельзя удалить задание во время подготовки 2K", routes)
        self.assertIn(
            'shutil.rmtree(TMP_DIR / "gflow_images" / image_id, ignore_errors=True)',
            provider,
        )


if __name__ == "__main__":
    unittest.main()
