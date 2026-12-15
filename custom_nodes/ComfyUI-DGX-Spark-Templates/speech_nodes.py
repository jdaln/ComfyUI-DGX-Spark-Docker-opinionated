"""Speech to text and text to speech for the dialogue and subtitle templates.

Whisper Speech to Text runs OpenAI's Whisper large-v3 through transformers and
prints one `[start - end] word` line per word, the format Word Timestamps to
Subtitles reads. Whisper times words in all of its 100 languages, Finnish
included.

Chatterbox Speech runs either Resemble AI's multilingual Chatterbox or
Finnish-NLP's Finnish fine-tune of it. The fine-tune is run the way its model
card does: its T3 over the multilingual vocabulary, text without a language tag
or lowercasing, and the base model's S3Gen, voice encoder and default voice.
The model classes come from filliptm's ComfyUI_Fill-ChatterBox. Its own nodes
sample without upstream Chatterbox's alignment check, and the multilingual
model then talks on after the text in every language tried here, so this node
samples itself, with that check (see _StopGuard). A line that still comes back
too long for its text is made again with the next seed, three tries at most.

Nemotron Speech to Text runs NVIDIA's Nemotron 3.5 Transcribe through the
nemo-speech CLI of NeMo-Speech.cpp, built into the image, once per clip. It
frees ComfyUI's models first; the child process gives its memory back when it
exits. Same outputs as Whisper Speech to Text.

Cohere Speech to Text runs Cohere Transcribe 2 through the crispasr CLI of
CrispASR, built into the image, once per clip: 14 languages, Finnish not among
them. Its own word times held on long recordings, so they are used as they are.
Canary Speech to Text runs NVIDIA Canary 1B v2 the same way (25 European
languages; the best Swedish). Parakeet Speech to Text runs Parakeet TDT 0.6B v3
through nemo-speech; its word times held where Nemotron's and Canary's ran late,
so it can also give another model's text its times. All three: same outputs as
Whisper Speech to Text. Measured: Cohere for its 14 languages (0.8-1.2 %
character errors in Arabic, French, Spanish and German), Canary for Swedish,
Nemotron's text on Parakeet's times for Finnish and Estonian.

Voice Isolator runs Inworld's offline Voice Isolator v1 through the
inworld-voice-isolation package and returns the voice and the removed
background. It is not under ComfyUI's model management, so it is dropped after
each run unless keep_model_loaded is set.

All seven read their files from models/ and download any that are missing from
Hugging Face on first use; the asset profiles provision them in advance.
"""

import difflib
import gc
import json
import os
import subprocess
import sys
import tempfile
import time
import unicodedata
import wave

import numpy as np
import torch
import torch.nn.functional as F
import torchaudio

import comfy.model_management
import comfy.utils
import folder_paths

from .speech_text_nodes import language_code, longest_speech_seconds

WHISPER_REPO = "openai/whisper-large-v3"
WHISPER_DIR = os.path.join(folder_paths.models_dir, "stt", "whisper", "whisper-large-v3")
WHISPER_FILES = ("config.json", "generation_config.json", "preprocessor_config.json", "model.safetensors",
                 "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt", "normalizer.json",
                 "added_tokens.json", "special_tokens_map.json")
CHATTERBOX_REPO = "ResembleAI/chatterbox"
CHATTERBOX_DIR = os.path.join(folder_paths.models_dir, "chatterbox", "chatterbox_multilingual")
CHATTERBOX_FILES = ("ve.pt", "s3gen.pt", "grapheme_mtl_merged_expanded_v1.json", "conds.pt")
MULTILINGUAL_FILES = ("t3_mtl23ls_v2.safetensors", "Cangjie5_TC.json")
FINNISH_REPO = "Finnish-NLP/Chatterbox-Finnish"
FINNISH_DIR = os.path.join(folder_paths.models_dir, "chatterbox", "chatterbox_finnish")
FINNISH_FILE = "models/best_finnish_multilingual_cp986.safetensors"
FINNISH = "Finnish (Finnish-NLP fine-tune)"
MULTILINGUAL = "Multilingual (Resemble AI)"
LANGUAGES = ("Arabic (ar)", "Chinese (zh)", "Danish (da)", "Dutch (nl)", "English (en)", "Finnish (fi)", "French (fr)",
             "German (de)", "Greek (el)", "Hebrew (he)", "Hindi (hi)", "Italian (it)", "Japanese (ja)", "Korean (ko)",
             "Malay (ms)", "Norwegian (no)", "Polish (pl)", "Portuguese (pt)", "Russian (ru)", "Spanish (es)",
             "Swahili (sw)", "Swedish (sv)", "Turkish (tr)")
VOICE_ISOLATOR_REPO = "inworld/voice-isolator"
VOICE_ISOLATOR_FILE = "denoiser.safetensors"  # the offline v1 model; denoiser_realtime is the streaming one
VOICE_ISOLATOR_DIR = os.path.join(folder_paths.models_dir, "voice_isolator")
NEMO_SPEECH_BIN = os.environ.get("NEMO_SPEECH_BIN", "/opt/nemo-speech/bin/nemo-speech")
NEMOTRON_REPO = "AtomicChat/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B-GGUF"
NEMOTRON_DIR = os.path.join(folder_paths.models_dir, "stt", "nemotron")
NEMOTRON_DECODER = "NVIDIA-Nemotron-3.5-Transcribe-30B-A4B-AD-NVFP4.gguf"
NEMOTRON_ENCODER = "NVIDIA-Nemotron-3.5-Transcribe-30B-A4B-Encoder-F16.gguf"  # the decoder names it; keep the name
NEMOTRON_LANGUAGES = {
    "Arabic": "ar", "Bengali": "bn", "Bulgarian": "bg", "Chinese": "zh", "Croatian": "hr", "Czech": "cs",
    "Danish": "da", "Dutch": "nl", "English": "en", "Estonian": "et", "Filipino": "tl", "Finnish": "fi",
    "French": "fr", "German": "de", "Greek": "el", "Hebrew": "he", "Hindi": "hi", "Hungarian": "hu",
    "Indonesian": "id", "Italian": "it", "Japanese": "ja", "Korean": "ko", "Latvian": "lv", "Lithuanian": "lt",
    "Maltese": "mt", "Marathi": "mr", "Polish": "pl", "Portuguese": "pt", "Romanian": "ro", "Russian": "ru",
    "Slovak": "sk", "Slovenian": "sl", "Spanish": "es", "Swedish": "sv", "Tamil": "ta", "Telugu": "te",
    "Thai": "th", "Turkish": "tr", "Ukrainian": "uk", "Vietnamese": "vi",
}
SPEECH_VOCAB = 6561  # S3 speech tokens; ids at or above it are control tokens
MAX_SPEECH_TOKENS = 1000  # 40 s at 25 tokens a second
TRIES = 3  # seeds tried for a line that comes back too long
# A voice whose sample speaks the text's own language (Load Character's "language", from <Name>.lang) is spoken
# with guidance and a calmer temperature: on 29 short French lines in three runs, 1 in 22 talked on after its end
# against 1 in 4 with the cross-language setting (cfg 0, temperature 0.8). Finnish and English keep their own.
NATIVE_CFG = 0.7
NATIVE_TEMPERATURE = 0.5

_LOADED = {}


def _fetch(repo_id, filenames, folder):
    """Local paths of the files, downloading the missing ones into folder."""
    paths = []
    for name in filenames:
        path = os.path.join(folder, os.path.basename(name))
        if not os.path.exists(path):
            from huggingface_hub import hf_hub_download
            print(f"[speech] {path} is missing, downloading it from {repo_id}")
            fetched = hf_hub_download(repo_id, name, local_dir=folder)
            if os.path.abspath(fetched) != os.path.abspath(path):
                os.replace(fetched, path)
        paths.append(path)
    return paths


def _unload(key):
    if _LOADED.pop(key, None) is not None:
        gc.collect()
        comfy.model_management.soft_empty_cache()


def _whisper_languages():
    from transformers.models.whisper.tokenization_whisper import LANGUAGES as WHISPER_LANGUAGES
    return ["auto"] + sorted(f"{name.title()} ({code})" for code, name in WHISPER_LANGUAGES.items())


class WhisperSpeechToText:
    INPUT_IS_LIST = True

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "audio": ("AUDIO",),
                "language": (_whisper_languages(), {"default": "auto",
                                                    "tooltip": "The spoken language. auto detects it in every "
                                                               "30-second stretch."}),
                "keep_model_loaded": ("BOOLEAN", {"default": False}),
            },
        }

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("text", "timestamps")
    OUTPUT_IS_LIST = (True, True)
    FUNCTION = "transcribe"
    CATEGORY = "audio/speech"
    DESCRIPTION = ("Writes down speech with Whisper large-v3. timestamps holds one [start - end] word line per "
                   "word, for Word Timestamps to Subtitles. Given a list of clips, it loads the model once for "
                   "all of them.")

    @staticmethod
    def _run(audio, language):
        if "whisper" not in _LOADED:
            from transformers import WhisperForConditionalGeneration, WhisperProcessor, pipeline
            _fetch(WHISPER_REPO, WHISPER_FILES, WHISPER_DIR)
            device = comfy.model_management.get_torch_device()
            # word timings come from cross-attention weights, which only the eager attention returns
            model = WhisperForConditionalGeneration.from_pretrained(
                WHISPER_DIR, dtype=torch.float16, attn_implementation="eager").to(device)
            processor = WhisperProcessor.from_pretrained(WHISPER_DIR)
            _LOADED["whisper"] = pipeline("automatic-speech-recognition", model=model, tokenizer=processor.tokenizer,
                                          feature_extractor=processor.feature_extractor, chunk_length_s=30,
                                          dtype=torch.float16, device=device)
        speech = audio["waveform"][0].float().mean(0).cpu()
        if audio["sample_rate"] != 16000:
            speech = torchaudio.functional.resample(speech, audio["sample_rate"], 16000)
        options = {"task": "transcribe"}
        if language != "auto":
            options["language"] = language.rsplit("(", 1)[1].rstrip(")")
        # batch_size 1: with word timestamps, batches of 8 took over 80 GB on 2 minutes of speech and were slower
        return _LOADED["whisper"]({"raw": speech.numpy(), "sampling_rate": 16000}, return_timestamps="word",
                                  generate_kwargs=options, batch_size=1)

    @staticmethod
    def _word_lines(result):
        words = [chunk for chunk in result.get("chunks", []) if chunk["text"].strip()]
        lines = []
        for i, chunk in enumerate(words):
            start, end = chunk["timestamp"]
            if start is None:
                continue
            if end is None:  # the last word of a chunk can come back open-ended
                end = words[i + 1]["timestamp"][0] if i + 1 < len(words) else None
                end = end if end is not None and end > start else start + 0.5
            # the first word after a pause or music can start at the pause (0.00 - 9.48 for "Hyvät");
            # no word is said that slowly, so start it a plausible length before its end
            start = max(start, end - max(1.0, 0.1 * len(chunk["text"].strip())))
            lines.append(f"[{start:.2f} - {end:.2f}] {chunk['text'].strip()}")
        return "\n".join(lines)

    def transcribe(self, audio, language, keep_model_loaded):
        texts, stamps = [], []
        progress = comfy.utils.ProgressBar(len(audio))
        try:
            for clip in audio:
                comfy.model_management.throw_exception_if_processing_interrupted()
                if not clip or "waveform" not in clip:  # a video without a sound track gives no audio
                    raise ValueError("There is no sound to write down: the video has no sound track. Use a clip "
                                     "in which people speak.")
                result = self._run(clip, language[0])
                texts.append(result["text"].strip())
                stamps.append(self._word_lines(result))
                progress.update(1)
        finally:
            if not keep_model_loaded[0]:
                _unload("whisper")
        return (texts, stamps)


def _chatterbox_modules():
    """The tts, mtl_tts and t3 modules of the Chatterbox code ComfyUI_Fill-ChatterBox loaded."""
    import nodes
    fl_node = nodes.NODE_CLASS_MAPPINGS.get("FL_ChatterboxMultilingualTTS")
    if fl_node is None:
        raise RuntimeError("Chatterbox Speech uses the Chatterbox code in filliptm's ComfyUI_Fill-ChatterBox, "
                           "which is not installed.")
    fl = sys.modules[fl_node.__module__]
    tts = sys.modules[fl.ChatterboxTTS.__module__]
    return tts, sys.modules[fl.ChatterboxMultilingualTTS.__module__], sys.modules[tts.T3.__module__]


def _load_chatterbox(finnish):
    from safetensors.torch import load_file
    tts, mtl, t3_module = _chatterbox_modules()
    _fetch(CHATTERBOX_REPO, CHATTERBOX_FILES, CHATTERBOX_DIR)
    if finnish:
        t3_path = _fetch(FINNISH_REPO, (FINNISH_FILE,), FINNISH_DIR)[0]
    else:
        t3_path = _fetch(CHATTERBOX_REPO, MULTILINGUAL_FILES, CHATTERBOX_DIR)[0]
    device = comfy.model_management.get_torch_device()

    def base(name):
        return os.path.join(CHATTERBOX_DIR, name)

    ve = tts.VoiceEncoder()
    ve.load_state_dict(torch.load(base("ve.pt"), weights_only=True, map_location="cpu"))
    t3 = tts.T3(t3_module.T3Config.multilingual())
    t3.load_state_dict({k[3:] if k.startswith("t3.") else k: v for k, v in load_file(t3_path).items()})
    s3gen = tts.S3Gen()
    s3gen.load_state_dict(torch.load(base("s3gen.pt"), weights_only=True, map_location="cpu"))
    for part in (ve, t3, s3gen):
        part.to(device).eval()
    vocab = base("grapheme_mtl_merged_expanded_v1.json")
    tokenizer = tts.EnTokenizer(vocab) if finnish else mtl.MTLTokenizer(vocab)
    conds = tts.Conditionals.load(base("conds.pt"), map_location="cpu").to(device)
    return tts.ChatterboxTTS(t3, s3gen, ve, tokenizer, device, conds=conds)


class _StopGuard:
    """Ends the speech when the text has been read, as upstream Chatterbox does.

    Three attention heads of the T3 track where in the text it is. Until the
    last text tokens are reached the stop token is suppressed. After that,
    attention that stays on the end (a held sound) or goes back into the text (a
    repeat) forces it, as does one speech token ten times in a row. Adapted from
    Resemble AI's AlignmentStreamAnalyzer (MIT), with the ten-token limit
    Finnish-NLP chose for Finnish long vowels. The heads only report their
    weights under eager attention, so the T3 runs eager while the guard watches.
    """

    HEADS = ((12, 15), (13, 11), (9, 2))  # (layer, head)

    def __init__(self, tfmr, text_start, text_end, eos):
        self.start, self.end, self.eos = text_start, text_end, eos
        self.alignment = torch.zeros(0, text_end - text_start)
        self.frame = 0
        self.position = 0
        self.completed_at = None
        self.tokens = []
        self.weights = [None] * len(self.HEADS)
        self.handles = [tfmr.layers[layer].self_attn.register_forward_hook(self._spy(k, head))
                        for k, (layer, head) in enumerate(self.HEADS)]

    def _spy(self, k, head):
        def hook(module, args, output):
            if isinstance(output, tuple) and len(output) > 1 and output[1] is not None:
                self.weights[k] = output[1][0, head].float().cpu()  # the conditional row of the CFG pair
        return hook

    def close(self):
        for handle in self.handles:
            handle.remove()

    def step(self, logits, last_token):
        if any(weights is None for weights in self.weights):
            raise RuntimeError("Chatterbox Speech could not read the T3's attention weights, which it needs to end "
                               "the speech on time.")
        attention = torch.stack(self.weights).mean(0)
        i, j = self.start, self.end
        # the first pass covers the whole prompt; after that the cache gives one row per step
        chunk = (attention[j:, i:j] if self.frame == 0 else attention[:, i:j]).clone()
        chunk[:, self.frame + 1:] = 0
        self.alignment = torch.cat((self.alignment, chunk), dim=0)
        steps, length = self.alignment.shape
        position = int(chunk[-1].argmax())
        if -4 < position - self.position < 7:
            self.position = position
        if self.completed_at is None and self.position >= length - 3:
            self.completed_at = steps
        self.tokens = (self.tokens + [last_token])[-10:]
        stop = len(self.tokens) == 10 and len(set(self.tokens)) == 1
        if self.completed_at is not None:
            tail = self.alignment[self.completed_at:]
            stop = stop or bool(tail[:, -3:].sum(dim=0).max() >= 5) or bool(tail[:, :-5].max(dim=1).values.sum() > 5)
        if position < length - 3 and length > 5:
            logits[..., self.eos] = -2 ** 15
        if stop:
            logits = torch.full_like(logits, -2 ** 15)
            logits[..., self.eos] = 2 ** 15
        self.frame += 1
        return logits


def _sample(model, t3_module, tokens, temperature, cfg_weight, repetition_penalty, min_p, top_p):
    """Speech tokens for one line: ComfyUI_Fill-ChatterBox's sampling loop with the stop guard."""
    from transformers.generation.logits_process import (MinPLogitsWarper, RepetitionPenaltyLogitsProcessor,
                                                        TopPLogitsWarper)
    t3, hp = model.t3, model.t3.hp
    tokens = tokens.long()  # the logits processors index with these
    start = hp.start_speech_token * torch.ones_like(tokens[:, :1])
    embeds, cond_length = t3.prepare_input_embeds(t3_cond=model.conds.t3, text_tokens=tokens, speech_tokens=start,
                                                  cfg_weight=cfg_weight)
    backend = t3_module.T3HuggingfaceBackend(config=t3.cfg, llama=t3.tfmr, speech_enc=t3.speech_emb,
                                             speech_head=t3.speech_head, alignment_stream_analyzer=None)
    bos = start[:1]
    bos_embed = t3.speech_emb(bos) + t3.speech_pos_emb.get_fixed_embedding(0)
    inputs = torch.cat([embeds, torch.cat([bos_embed, bos_embed])], dim=1)
    processors = (RepetitionPenaltyLogitsProcessor(penalty=float(repetition_penalty)), MinPLogitsWarper(min_p=min_p),
                  TopPLogitsWarper(top_p=top_p))
    guard = _StopGuard(t3.tfmr, cond_length, cond_length + tokens.size(-1), hp.stop_speech_token)
    config = t3.tfmr.config
    attention = config._attn_implementation
    config._attn_implementation = "eager"
    generated = bos.clone()
    try:
        output = backend(inputs_embeds=inputs, past_key_values=None, use_cache=True, output_attentions=True,
                         output_hidden_states=True, return_dict=True)
        for i in range(MAX_SPEECH_TOKENS):
            logits = output.logits[:, -1, :]
            # rows: with the text, and with it zeroed; cfg_weight 0 leaves the first
            logits = logits[0:1] + cfg_weight * (logits[0:1] - logits[1:2])
            logits = guard.step(logits, int(generated[0, -1]))
            if temperature != 1.0:
                logits = logits / temperature
            for processor in processors:
                logits = processor(generated, logits)
            token = torch.multinomial(torch.softmax(logits, dim=-1), num_samples=1)
            generated = torch.cat([generated, token], dim=1)
            if int(token) == hp.stop_speech_token:
                break
            embed = t3.speech_emb(token) + t3.speech_pos_emb.get_fixed_embedding(i + 1)
            output = backend(inputs_embeds=torch.cat([embed, embed]), past_key_values=output.past_key_values,
                             output_attentions=True, output_hidden_states=True, return_dict=True)
    finally:
        guard.close()
        config._attn_implementation = attention
    return generated[0, 1:]


def _write_wav(path, audio):
    mono = audio["waveform"][0].float().mean(0).clamp(-1.0, 1.0).cpu().numpy()
    with wave.open(path, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(int(audio["sample_rate"]))
        handle.writeframes((mono * 32767.0).astype("<i2").tobytes())


class ChatterboxSpeech:
    INPUT_IS_LIST = True

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "voice": ("AUDIO", {"tooltip": "A clear sample of the voice to copy, 6 to 15 seconds."}),
                "text": ("STRING", {"multiline": True,
                                    "default": "Hei! Tämä on suomenkielistä puhetta hienosäädetyllä Chatterbox-mallilla."}),
                "model": ([FINNISH, MULTILINGUAL], {"default": FINNISH,
                                                    "tooltip": "The Finnish fine-tune speaks only Finnish. The "
                                                               "multilingual model speaks the language set below."}),
                "language": (list(LANGUAGES), {"default": "English (en)",
                                               "tooltip": "The text's language, for the multilingual model."}),
                "exaggeration": ("FLOAT", {"default": 0.5, "min": 0.25, "max": 2.0, "step": 0.05,
                                           "tooltip": "Above 0.5 the delivery gets more expressive."}),
                "cfg_weight": ("FLOAT", {"default": 0.3, "min": 0.0, "max": 1.0, "step": 0.05,
                                         "tooltip": "How closely the pacing follows the voice sample. With a sample "
                                                    "in another language than the text, 0 keeps its accent out."}),
                "temperature": ("FLOAT", {"default": 0.8, "min": 0.05, "max": 2.0, "step": 0.05}),
                "repetition_penalty": ("FLOAT", {"default": 1.5, "min": 1.0, "max": 3.0, "step": 0.1}),
                "min_p": ("FLOAT", {"default": 0.05, "min": 0.0, "max": 1.0, "step": 0.01}),
                "top_p": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xFFFFFFFF, "control_after_generate": True}),
                "keep_model_loaded": ("BOOLEAN", {"default": False}),
            },
            "optional": {
                "speech_language": ("STRING", {"forceInput": True,
                                               "tooltip": "When connected, overrides model and language: Finnish "
                                                          "uses the Finnish fine-tune, any other language the "
                                                          "multilingual model. Outside Finnish and English, "
                                                          "cfg_weight is 0, so a voice sample in another language "
                                                          "brings no accent; a voice whose sample is in the text's "
                                                          "language (Load Character's .lang) gets cfg 0.7 and "
                                                          "temperature 0.5, which talk on far less often."}),
            },
        }

    RETURN_TYPES = ("AUDIO",)
    RETURN_NAMES = ("audio",)
    OUTPUT_IS_LIST = (True,)
    FUNCTION = "speak"
    CATEGORY = "audio/speech"
    DESCRIPTION = ("Speech in the voice of a sample with Chatterbox: Finnish-NLP's Finnish fine-tune, or Resemble "
                   "AI's multilingual model in 23 languages. Given a list of lines, as Dialogue Script makes, it "
                   "speaks each one with its own voice sample.")

    def speak(self, voice, text, model, language, exaggeration, cfg_weight, temperature, repetition_penalty, min_p,
              top_p, seed, keep_model_loaded, speech_language=None):
        if len(voice) not in (1, len(text)):
            raise ValueError(f"Got {len(voice)} voice samples for {len(text)} lines.")
        finnish, code, cfg = model[0] == FINNISH, language[0].rsplit("(", 1)[1].rstrip(")"), cfg_weight[0]
        foreign_cfg = cfg  # for a voice sample in another language than the text
        if speech_language:
            code = language_code(speech_language[0])
            if not any(name.endswith(f"({code})") for name in LANGUAGES):
                raise ValueError(f"Chatterbox does not speak {speech_language[0]!r}. It speaks {', '.join(LANGUAGES)}.")
            finnish = code == "fi"
            if code not in ("fi", "en"):
                foreign_cfg = 0.0  # keeps a sample's accent out of the text's language
        settings = dict(exaggeration=exaggeration[0], cfg_weight=foreign_cfg, temperature=temperature[0],
                        repetition_penalty=repetition_penalty[0], min_p=min_p[0], top_p=top_p[0], seed=seed[0])
        try:
            clips = self._speak_all(voice, text, finnish, code, **settings)
        finally:
            if not keep_model_loaded[0]:
                _unload("chatterbox")
        return (clips,)

    @staticmethod
    def _speak_all(voice, text, finnish, language, exaggeration, cfg_weight, temperature, repetition_penalty, min_p,
                   top_p, seed):
        if _LOADED.get("chatterbox", (None,))[0] != finnish:
            _unload("chatterbox")
            _LOADED["chatterbox"] = (finnish, _load_chatterbox(finnish))
        model = _LOADED["chatterbox"][1]
        tts, mtl, t3_module = _chatterbox_modules()
        progress = comfy.utils.ProgressBar(len(text))
        clips = []
        handle, sample_path = tempfile.mkstemp(suffix=".wav")
        os.close(handle)
        try:
            for i, line in enumerate(text):
                comfy.model_management.throw_exception_if_processing_interrupted()
                if not line.strip():
                    raise ValueError(f"Line {i + 1} is empty.")
                sample = voice[min(i, len(voice) - 1)]
                _write_wav(sample_path, sample)
                line_cfg, line_temperature = cfg_weight, temperature
                if language not in ("fi", "en") and sample.get("language") == language:
                    line_cfg, line_temperature = NATIVE_CFG, NATIVE_TEMPERATURE
                # the model now and then misses its stop token and talks on: then the next seed is tried
                for attempt in range(TRIES):
                    torch.manual_seed(seed + attempt)
                    model.prepare_conditionals(sample_path, exaggeration=exaggeration)
                    if finnish:
                        tokens = model.tokenizer.text_to_tokens(tts.punc_norm(line))
                    else:
                        tokens = model.tokenizer.text_to_tokens(mtl.punc_norm(line), language_id=language)
                    tokens = torch.cat([tokens, tokens], dim=0).to(model.device)  # the CFG pair
                    tokens = F.pad(tokens, (1, 0), value=model.t3.hp.start_text_token)
                    tokens = F.pad(tokens, (0, 1), value=model.t3.hp.stop_text_token)
                    with torch.inference_mode():
                        speech = _sample(model, t3_module, tokens, line_temperature, line_cfg, repetition_penalty,
                                         min_p, top_p)
                        speech = tts.drop_invalid_tokens(speech)
                        speech = speech[speech < SPEECH_VOCAB].to(model.device)
                        wav, _ = model.s3gen.inference(speech_tokens=speech, ref_dict=model.conds.gen)
                    wav = wav.squeeze(0).detach().cpu().numpy()
                    if not finnish:  # the multilingual model can end on noise; ComfyUI_Fill-ChatterBox trims it
                        wav = mtl.ChatterboxMultilingualTTS._trim_trailing_silence(model, wav)
                    seconds = len(wav) / model.sr
                    if seconds <= longest_speech_seconds(line):
                        break
                    print(f"[chatterbox] line {i + 1} came back {seconds:.1f} s long for {len(line)} characters"
                          + ("; trying the next seed" if attempt + 1 < TRIES else ""))
                if model.watermarker is not None:
                    wav = model.watermarker.apply_watermark(wav, sample_rate=model.sr)
                clip = torch.from_numpy(np.ascontiguousarray(wav, dtype=np.float32)).reshape(1, 1, -1)
                clips.append({"waveform": clip, "sample_rate": model.sr})
                progress.update(1)
        finally:
            os.remove(sample_path)
        return clips


class VoiceIsolator:
    """Inworld Voice Isolator v1, offline model: the voice of a recording without its background."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "audio": ("AUDIO",),
            "keep_model_loaded": ("BOOLEAN", {"default": False}),
        }}

    RETURN_TYPES = ("AUDIO", "AUDIO")
    RETURN_NAMES = ("voice", "background")
    FUNCTION = "isolate"
    CATEGORY = "audio/speech"
    DESCRIPTION = ("Separates the voice in a recording from noise, music and room sound with Inworld's Voice "
                   "Isolator v1 (offline model, 48 kHz, Apache-2.0). background is what was removed. Use it on a "
                   "reference voice before cloning, or on speech before Whisper.")

    @staticmethod
    def _model():
        if "voice_isolator" not in _LOADED:
            from inworld import voice_isolation
            (path,) = _fetch(VOICE_ISOLATOR_REPO, (VOICE_ISOLATOR_FILE,), VOICE_ISOLATOR_DIR)
            _LOADED["voice_isolator"] = voice_isolation.VoiceIsolator(
                path, device=comfy.model_management.get_torch_device())
        return _LOADED["voice_isolator"]

    def isolate(self, audio, keep_model_loaded):
        if not audio or "waveform" not in audio:
            raise ValueError("There is no sound to clean: connect a clip with speech in it.")
        rate = audio["sample_rate"]
        try:
            model = self._model()
            voices, backgrounds = [], []
            for wave_ in audio["waveform"]:
                comfy.model_management.throw_exception_if_processing_interrupted()
                mono = wave_.float().mean(0)
                voice = model.isolate(mono.to(model.device), rate)
                voice = torch.as_tensor(voice).float().reshape(-1).cpu()
                voice = F.pad(voice, (0, max(0, mono.shape[-1] - voice.shape[-1])))[:mono.shape[-1]]
                voices.append(voice.reshape(1, -1))
                backgrounds.append((mono - voice).reshape(1, -1))
        finally:
            if not keep_model_loaded:
                _unload("voice_isolator")
        return ({"waveform": torch.stack(voices), "sample_rate": rate},
                {"waveform": torch.stack(backgrounds), "sample_rate": rate})


WORD_TIMES = ["Parakeet where it knows the language", "Nemotron"]


class NemotronSpeechToText:
    INPUT_IS_LIST = True

    @classmethod
    def INPUT_TYPES(cls):
        languages = ["auto"] + [f"{name} ({code})" for name, code in sorted(NEMOTRON_LANGUAGES.items())]
        return {
            "required": {
                "audio": ("AUDIO",),
                "language": (languages, {"default": "auto",
                                         "tooltip": "The spoken language. Name it when you know it: with auto, "
                                                    "short clips can come out in another language."}),
            },
            "optional": {
                "word_times": (WORD_TIMES, {"default": WORD_TIMES[0],
                                            "tooltip": "Nemotron's own word times drift on long recordings (sentence "
                                                       "ends up to 94 s off on 12 min of Finnish). Parakeet TDT 0.6B "
                                                       "v3 times its words right in 25 European languages: with the "
                                                       "language named and its model there, the text gets its "
                                                       "times."}),
            },
        }

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("text", "timestamps")
    OUTPUT_IS_LIST = (True, True)
    FUNCTION = "transcribe"
    CATEGORY = "audio/speech"
    DESCRIPTION = ("Writes down speech with NVIDIA Nemotron 3.5 Transcribe (30B, 4B active) through NeMo-Speech.cpp. "
                   "timestamps holds one [start - end] word line per word, for Word Timestamps to Subtitles; in the "
                   "25 European languages Parakeet knows, Parakeet's times by default. It frees ComfyUI's models "
                   "first; the model needs about 21 GB and is gone after the run.")

    @staticmethod
    def _run(wav_path, language, decoder):
        command = [NEMO_SPEECH_BIN, "--quiet", "transcribe", wav_path, "--model", decoder, "--format", "json"]
        if language != "auto":
            command += ["-l", language.rsplit("(", 1)[1].rstrip(")")]
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            child = subprocess.Popen(command, stdout=out, stderr=err)
            try:
                while child.poll() is None:
                    comfy.model_management.throw_exception_if_processing_interrupted()
                    time.sleep(0.2)
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(10)
                    except subprocess.TimeoutExpired:
                        child.kill()
            out.seek(0)
            err.seek(0)
            if child.returncode != 0:
                raise RuntimeError(f"nemo-speech failed ({child.returncode}): "
                                   f"{err.read().decode(errors='replace')[-2000:]}")
            return json.loads(out.read().decode())

    @staticmethod
    def _word_lines(result):
        return "\n".join(f"[{w['start']:.2f} - {w['end']:.2f}] {w['word'].strip()}"
                         for w in result.get("words", []) if w["word"].strip())

    def transcribe(self, audio, language, word_times=None):
        if not os.path.exists(NEMO_SPEECH_BIN):
            raise RuntimeError(f"{NEMO_SPEECH_BIN} is missing: this image was built without NeMo-Speech.cpp. "
                               "Rebuild it with `docker compose build comfy`.")
        decoder, _ = _fetch(NEMOTRON_REPO, (NEMOTRON_DECODER, NEMOTRON_ENCODER), NEMOTRON_DIR)
        code = _code(language[0]) if language[0] != "auto" else ""
        parakeet = os.path.join(PARAKEET_DIR, PARAKEET_FILE)
        retime = (word_times or WORD_TIMES)[0] == WORD_TIMES[0] and code in EUROPEAN_LANGUAGES.values()
        if retime and not os.path.exists(parakeet):  # serve is offline: nothing is downloaded at run time
            print(f"[speech] {parakeet} is missing (profile parakeet-tdt-0.6b-v3): Nemotron's own word times kept")
            retime = False
        comfy.model_management.unload_all_models()
        comfy.model_management.soft_empty_cache()
        texts, stamps = [], []
        progress = comfy.utils.ProgressBar(len(audio))
        with tempfile.TemporaryDirectory() as folder:
            for i, clip in enumerate(audio):
                comfy.model_management.throw_exception_if_processing_interrupted()
                if not clip or "waveform" not in clip:  # a video without a sound track gives no audio
                    raise ValueError("There is no sound to write down: the video has no sound track. Use a clip "
                                     "in which people speak.")
                speech = clip["waveform"][:1].float().mean(1, keepdim=True)
                if clip["sample_rate"] != 16000:
                    speech = torchaudio.functional.resample(speech, clip["sample_rate"], 16000)
                path = os.path.join(folder, f"clip_{i}.wav")
                _write_wav(path, {"waveform": speech, "sample_rate": 16000})
                result = self._run(path, language[0], decoder)
                text = result.get("text", "").strip()
                heard = _parakeet_words(path, code, parakeet) if retime and text else []
                if heard:
                    aligned = _align(text.split(), heard)
                    texts.append(text if len(aligned) == len(text.split()) else " ".join(w for _, _, w in aligned))
                    stamps.append(_lines(aligned))
                else:
                    texts.append(text)
                    stamps.append(self._word_lines(result))
                progress.update(1)
        return (texts, stamps)


CRISPASR_BIN = os.environ.get("CRISPASR_BIN", "/opt/crispasr/bin/crispasr")
COHERE_REPO = "cstr/cohere-transcribe-2.0-GGUF"
COHERE_DIR = os.path.join(folder_paths.models_dir, "stt", "cohere")
COHERE_FILE = "cohere-transcribe-2-q8_0.gguf"
COHERE_LANGUAGES = {"Arabic": "ar", "German": "de", "Greek": "el", "English": "en", "Spanish": "es", "French": "fr",
                    "Italian": "it", "Japanese": "ja", "Korean": "ko", "Dutch": "nl", "Polish": "pl",
                    "Portuguese": "pt", "Vietnamese": "vi", "Chinese": "zh"}


class CohereSpeechToText:
    INPUT_IS_LIST = True

    @classmethod
    def INPUT_TYPES(cls):
        languages = ["auto"] + [f"{name} ({code})" for name, code in sorted(COHERE_LANGUAGES.items())]
        return {
            "required": {
                "audio": ("AUDIO",),
                "language": (languages, {"default": "auto",
                                         "tooltip": "The spoken language. Name it when you know it; auto needs "
                                                    "about 4 s of speech to tell."}),
            },
        }

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("text", "timestamps")
    OUTPUT_IS_LIST = (True, True)
    FUNCTION = "transcribe"
    CATEGORY = "audio/speech"
    DESCRIPTION = ("Writes down speech with Cohere Transcribe 2 (2B, Apache-2.0) through CrispASR: 14 languages, "
                   "Finnish not among them. On 8 minutes of FLEURS it made 0.8-1.0 % character errors in Arabic, "
                   "French, Spanish and German in about 4 s, with word times that held. timestamps holds one "
                   "[start - end] word line per word, for Word Timestamps to Subtitles.")

    def transcribe(self, audio, language):
        if not os.path.exists(CRISPASR_BIN):
            raise RuntimeError(f"{CRISPASR_BIN} is missing: this image was built without CrispASR. "
                               "Rebuild it with `docker compose build comfy`.")
        model = _fetch(COHERE_REPO, (COHERE_FILE,), COHERE_DIR)[0]
        command = [CRISPASR_BIN, "--backend", "cohere_v2", "-m", model, "-oj", "-ojf", "-np"]
        if language[0] != "auto":
            command += ["-l", _code(language[0])]
        texts, stamps = [], []
        progress = comfy.utils.ProgressBar(len(audio))
        with tempfile.TemporaryDirectory() as folder:
            for i, path in enumerate(_clips_to_wavs(audio, folder)):
                base = os.path.join(folder, f"clip_{i}")
                _run_child(command + ["-f", path, "-of", base], output=None)
                text, lines = _crispasr_result(base)
                texts.append(text)
                stamps.append(lines)
                progress.update(1)
        return (texts, stamps)


PARAKEET_DIR = os.path.join(folder_paths.models_dir, "stt", "parakeet")
PARAKEET_REPO = "nvidia/parakeet-tdt-0.6b-v3"
PARAKEET_FILE = "parakeet-tdt-0.6b-v3.q8_0.gguf"
# the 25 European languages of Parakeet TDT 0.6B v3 and Canary 1B v2
EUROPEAN_LANGUAGES = {
    "Bulgarian": "bg", "Croatian": "hr", "Czech": "cs", "Danish": "da", "Dutch": "nl", "English": "en",
    "Estonian": "et", "Finnish": "fi", "French": "fr", "German": "de", "Greek": "el", "Hungarian": "hu",
    "Italian": "it", "Latvian": "lv", "Lithuanian": "lt", "Maltese": "mt", "Polish": "pl", "Portuguese": "pt",
    "Romanian": "ro", "Russian": "ru", "Slovak": "sk", "Slovenian": "sl", "Spanish": "es", "Swedish": "sv",
    "Ukrainian": "uk",
}
CANARY_REPO = "cstr/canary-1b-v2-GGUF"
CANARY_DIR = os.path.join(folder_paths.models_dir, "stt", "canary")
CANARY_FILE = "canary-1b-v2-q8_0.gguf"
CANARY_ALIGNER_REPO = "cstr/canary-ctc-aligner-GGUF"
CANARY_ALIGNER_FILE = "canary-ctc-aligner-q8_0.gguf"


def _code(language):
    return language.rsplit("(", 1)[1].rstrip(")") if "(" in language else ""


def _word_key(word):
    return "".join(c for c in unicodedata.normalize("NFC", word.lower()) if c.isalnum())


def _spread(words, start, end):
    lengths = [max(1, len(_word_key(w))) for w in words]
    total, t, out = sum(lengths), start, []
    for n in lengths:
        out.append((t, t + (end - start) * n / total))
        t = out[-1][1]
    return out


FILL_WORDS = 4  # a stretch only Parakeet heard, this many words or more, is filled with Parakeet's own words


def _align(words, timed):
    """words (the text to keep) on the times of timed [(start, end, word)]: matched words take their times, a
    differing stretch shares the span of the matching stretch by length, a word with nothing there sits between
    its neighbours. Where the text and the speech are far apart (FILL_WORDS words or more on one side, over twice
    the other), Parakeet's own words are kept: Nemotron dropped repeated passages of a looped 3-min recording and
    wrote another twice, and its words were spread over minutes and piled up at the end."""
    a, b = [_word_key(w) for w in words], [_word_key(t[2]) for t in timed]
    out = []  # [start or None, end or None, word]
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        heard, written = j2 - j1, i2 - i1
        if tag == "equal":
            out += [[timed[j1 + k][0], timed[j1 + k][1], words[i1 + k]] for k in range(written)]
        elif max(heard, written) >= FILL_WORDS and (heard > 2 * written or written > 2 * heard):
            # the two far apart: what Parakeet heard there (it heard every word on 12 min of Finnish), not text the
            # model left out, or wrote twice, which would be spread over minutes or piled up at the end
            out += [list(timed[j]) for j in range(j1, j2)]
        elif tag == "replace":
            out += [[s, e, w] for (s, e), w in zip(_spread(words[i1:i2], timed[j1][0], timed[j2 - 1][1]),
                                                   words[i1:i2])]
        elif tag == "delete":  # a word or two Parakeet missed: between its neighbours
            out += [[None, None, w] for w in words[i1:i2]]
    i = 0
    while i < len(out):
        if out[i][0] is None:
            prev_end = next((out[k][1] for k in range(i - 1, -1, -1) if out[k][0] is not None), 0.0)
            nxt = next((k for k in range(i + 1, len(out)) if out[k][0] is not None), len(out))
            next_start = out[nxt][0] if nxt < len(out) else prev_end + 0.3 * (nxt - i)
            spread = _spread([w for _, _, w in out[i:nxt]], prev_end, max(prev_end, next_start))
            for k, (s, e) in enumerate(spread):
                out[i + k][:2] = [s, e]
            i = nxt
        i += 1
    return [(s, e, w) for s, e, w in out]


def _lines(words):
    return "\n".join(f"[{s:.2f} - {e:.2f}] {w}" for s, e, w in words)


def _parakeet_words(path, code, model):
    """Parakeet TDT 0.6B v3's [(start, end, word)] for a 16 kHz WAV, in the language with that code."""
    result = _run_child([NEMO_SPEECH_BIN, "--quiet", "transcribe", path, "--model", model, "--language", code,
                         "--format", "json", "--word-times"])
    return [(float(w["start"]), float(w["end"]), w["word"].strip()) for w in result.get("words", [])
            if w["word"].strip()]


def _clips_to_wavs(audio, folder):
    """A 16 kHz mono WAV per clip of an AUDIO list."""
    paths = []
    for i, clip in enumerate(audio):
        if not clip or "waveform" not in clip:
            raise ValueError("There is no sound to write down: the video has no sound track. Use a clip in which "
                             "people speak.")
        speech = clip["waveform"][:1].float().mean(1, keepdim=True)
        if clip["sample_rate"] != 16000:
            speech = torchaudio.functional.resample(speech, clip["sample_rate"], 16000)
        path = os.path.join(folder, f"clip_{i}.wav")
        _write_wav(path, {"waveform": speech, "sample_rate": 16000})
        paths.append(path)
    return paths


class ParakeetSpeechToText:
    INPUT_IS_LIST = True

    @classmethod
    def INPUT_TYPES(cls):
        languages = [f"{name} ({code})" for name, code in sorted(EUROPEAN_LANGUAGES.items())]
        return {
            "required": {
                "audio": ("AUDIO",),
                "language": (languages, {"default": "Finnish (fi)"}),
            },
            "optional": {
                "text": ("STRING", {"forceInput": True,
                                    "tooltip": "Another model's transcript: kept as the text and given Parakeet's "
                                               "word times."}),
            },
        }

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("text", "timestamps")
    OUTPUT_IS_LIST = (True, True)
    FUNCTION = "transcribe"
    CATEGORY = "audio/speech"
    DESCRIPTION = ("NVIDIA Parakeet TDT 0.6B v3 through NeMo-Speech.cpp: 25 European languages, with word times "
                   "that held on long recordings (no word in a pause on 12 min of Finnish, where Nemotron's drifted "
                   "by up to 94 s). With text connected, that text is kept and its words get Parakeet's times; a "
                   "stretch of speech the text leaves out gets Parakeet's own words.")

    def transcribe(self, audio, language, text=None):
        if not os.path.exists(NEMO_SPEECH_BIN):
            raise RuntimeError(f"{NEMO_SPEECH_BIN} is missing: this image was built without NeMo-Speech.cpp.")
        model = _fetch(PARAKEET_REPO, (PARAKEET_FILE,), PARAKEET_DIR)[0]
        texts, stamps = [], []
        with tempfile.TemporaryDirectory() as folder:
            for i, path in enumerate(_clips_to_wavs(audio, folder)):
                result = _run_child([NEMO_SPEECH_BIN, "--quiet", "transcribe", path, "--model", model,
                                     "--language", _code(language[0]), "--format", "json", "--word-times"])
                words = [(float(w["start"]), float(w["end"]), w["word"].strip()) for w in result.get("words", [])
                         if w["word"].strip()]
                given = text[i] if text and i < len(text) else None
                if given and given.strip() and words:
                    aligned = _align(given.split(), words)
                    # the text as given, unless stretches only Parakeet heard were filled in
                    texts.append(given if len(aligned) == len(given.split()) else " ".join(w for _, _, w in aligned))
                    stamps.append(_lines(aligned))
                else:
                    texts.append(result.get("text", "").strip())
                    stamps.append(_lines(words))
        return (texts, stamps)


class CanarySpeechToText:
    INPUT_IS_LIST = True

    @classmethod
    def INPUT_TYPES(cls):
        languages = [f"{name} ({code})" for name, code in sorted(EUROPEAN_LANGUAGES.items())]
        return {"required": {"audio": ("AUDIO",), "language": (languages, {"default": "Swedish (sv)"})}}

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("text", "timestamps")
    OUTPUT_IS_LIST = (True, True)
    FUNCTION = "transcribe"
    CATEGORY = "audio/speech"
    DESCRIPTION = ("NVIDIA Canary 1B v2 through CrispASR: 25 European languages. The best Swedish text tried (2.99 % "
                   "character errors on 8 min, against 9.6-11.2 % for the others); its word times run late into "
                   "pauses, so give its text Parakeet's times with Parakeet Speech to Text.")

    def transcribe(self, audio, language):
        if not os.path.exists(CRISPASR_BIN):
            raise RuntimeError(f"{CRISPASR_BIN} is missing: this image was built without CrispASR.")
        model = _fetch(CANARY_REPO, (CANARY_FILE,), CANARY_DIR)[0]
        aligner = _fetch(CANARY_ALIGNER_REPO, (CANARY_ALIGNER_FILE,), CANARY_DIR)[0]
        code = _code(language[0])
        texts, stamps = [], []
        with tempfile.TemporaryDirectory() as folder:
            for i, path in enumerate(_clips_to_wavs(audio, folder)):
                base = os.path.join(folder, f"clip_{i}")
                _run_child([CRISPASR_BIN, "--backend", "canary", "-m", model, "-am", aligner, "-f", path, "-l", code,
                            "-tl", code, "-oj", "-ojf", "-of", base, "-np"], output=None)
                text, lines = _crispasr_result(base)
                texts.append(text)
                stamps.append(lines)
        return (texts, stamps)


def _run_child(command, output="json"):
    """Runs a speech CLI, stoppable from ComfyUI; returns its stdout parsed as JSON (output "json") or None."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        child = subprocess.Popen(command, stdout=out if output else subprocess.DEVNULL, stderr=err)
        try:
            while child.poll() is None:
                comfy.model_management.throw_exception_if_processing_interrupted()
                time.sleep(0.2)
        finally:
            if child.poll() is None:
                child.kill()
        if child.returncode != 0:
            err.seek(0)
            raise RuntimeError(f"{os.path.basename(command[0])} failed ({child.returncode}): "
                               f"{err.read().decode(errors='replace')[-2000:]}")
        if output:
            out.seek(0)
            return json.loads(out.read().decode())
    return None


def _crispasr_result(base):
    """(text, [start - end] word lines) of CrispASR's -oj -ojf output."""
    with open(base + ".json", encoding="utf-8") as handle:
        segments = json.load(handle).get("transcription", [])
    text = " ".join(seg["text"].strip() for seg in segments if seg["text"].strip())
    words = [(w["t0"] / 100, w["t1"] / 100, w["text"].strip()) for seg in segments for w in seg.get("words", [])
             if w["text"].strip()]
    return text, _lines(words)


NODE_CLASS_MAPPINGS = {
    "WhisperSpeechToText": WhisperSpeechToText,
    "NemotronSpeechToText": NemotronSpeechToText,
    "CohereSpeechToText": CohereSpeechToText,
    "ParakeetSpeechToText": ParakeetSpeechToText,
    "CanarySpeechToText": CanarySpeechToText,
    "ChatterboxSpeech": ChatterboxSpeech,
    "VoiceIsolator": VoiceIsolator,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "WhisperSpeechToText": "Whisper Speech to Text",
    "NemotronSpeechToText": "Nemotron Speech to Text",
    "CohereSpeechToText": "Cohere Transcribe 2 Speech to Text",
    "ParakeetSpeechToText": "Parakeet Speech to Text",
    "CanarySpeechToText": "Canary Speech to Text",
    "ChatterboxSpeech": "Chatterbox Speech",
    "VoiceIsolator": "Voice Isolator",
}
