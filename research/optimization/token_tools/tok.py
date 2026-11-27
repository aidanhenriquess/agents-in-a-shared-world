"""Exact prompt-token counting for the benchmark models, offline.
Qwen3.6 (MLX dir tokenizer.json) and Andy-4.2 (GGUF-embedded tokenizer) share the same BPE vocab+merges (checked:
merges identical, 247587). Chat templates: Qwen's chat_template.jinja; Andy's template extracted from the GGUF
(andy_chat_template.jinja here). Verified: count_chat(messages) == LM Studio usage.prompt_tokens on all 19 captured
real prompts (results/raw/stageB/*capture*/mindcraft/captured_prompts), diff 0, both models.
Needs a python with `tokenizers` and `jinja2` (venv: python3 -m venv v && v/bin/pip install tokenizers jinja2)."""
import json, os
from jinja2.sandbox import ImmutableSandboxedEnvironment
from tokenizers import Tokenizer
QDIR = os.path.expanduser('~/.lmstudio/models/mc-bench/Qwen3.6-35B-A3B-MLX-4bit-fp16')
HERE = os.path.dirname(os.path.abspath(__file__))
_tk = Tokenizer.from_file(QDIR + '/tokenizer.json')
TEMPLATES = {'qwen36': open(QDIR + '/chat_template.jinja').read(),
             'andy42': open(HERE + '/andy_chat_template.jinja').read()}
def _raise(m): raise Exception(m)
_env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=['jinja2.ext.loopcontrols'])
_env.globals['raise_exception'] = _raise
_env.filters['tojson'] = lambda x, ensure_ascii=False, indent=None, separators=None, sort_keys=False: json.dumps(
    x, ensure_ascii=ensure_ascii, indent=indent, separators=separators, sort_keys=sort_keys)
_tpl = {k: _env.from_string(v) for k, v in TEMPLATES.items()}
def count(text): return len(_tk.encode(text, add_special_tokens=False).ids)
def render_chat(messages, model='qwen36'):
    return _tpl[model].render(messages=messages, add_generation_prompt=True, bos_token='', eos_token='<|im_end|>')
def count_chat(messages, model='qwen36'): return count(render_chat(messages, model))
