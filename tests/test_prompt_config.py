import json
import tempfile
import unittest

from core.prompt_config import DEFAULT_PROMPTS, load_prompts, render_prompt


class TestPromptConfig(unittest.TestCase):
    def test_uses_defaults_when_config_file_is_missing(self):
        prompts = load_prompts("/path/that/does/not/exist.json")
        self.assertEqual(prompts, DEFAULT_PROMPTS)

    def test_overrides_prompts_and_renders_template_values(self):
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as handle:
            json.dump({"system": "custom system"}, handle)
            handle.flush()
            prompts = load_prompts(handle.name)

        self.assertEqual(prompts["system"], "custom system")
        self.assertEqual(
            render_prompt(prompts["daily_summary"], daily_log="work log").splitlines()[-1],
            "work log",
        )


if __name__ == "__main__":
    unittest.main()
