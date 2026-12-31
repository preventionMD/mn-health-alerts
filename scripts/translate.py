"""Offline English to Chinese model inference (Argos package, CTranslate2)."""
from pathlib import Path
import os, hashlib, zipfile, urllib.request, re
MODEL_URL="https://argos-net.com/v1/translate-en_zh-1_9.argosmodel"
SHA256="433e7c4f034d87fbe2353161e05f18646d7999452f801a4e1f0378522b9850ab"
MODEL_ID="argos-en-zh-1.9-ct2-v3.0"
BASE=Path(os.environ.get("MN_MODEL_DIR",str(Path.home()/".cache"/"mn-health-model")))
class OfflineTranslator:
    def __init__(self):
        import ctranslate2
        import sentencepiece
        root=BASE/"translate-en_zh-1_9"
        if not (root/"model"/"model.bin").exists() or not (root/"sentencepiece.model").exists():
            BASE.mkdir(parents=True,exist_ok=True)
            archive=BASE/"en_zh.argosmodel"
            if not archive.exists() or hashlib.sha256(archive.read_bytes()).hexdigest()!=SHA256:
                tmp=archive.with_suffix(".tmp")
                with urllib.request.urlopen(MODEL_URL,timeout=90) as response,tmp.open("wb") as f:
                    while chunk:=response.read(1024*1024): f.write(chunk)
                if hashlib.sha256(tmp.read_bytes()).hexdigest()!=SHA256: raise ValueError("Model checksum mismatch")
                tmp.replace(archive)
            with zipfile.ZipFile(archive) as z:
                # Only known model files; no executable content.
                for n in z.namelist():
                    if n.startswith("translate-en_zh-1_9/model/") and not n.endswith("/") or n=="translate-en_zh-1_9/sentencepiece.model":
                        p=(BASE/n).resolve()
                        if not p.is_relative_to(BASE.resolve()): raise ValueError("unsafe model path")
                        p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(n))
        self.sp=sentencepiece.SentencePieceProcessor(model_file=str(root/"sentencepiece.model"))
        self.model=ctranslate2.Translator(str(root/"model"),device="cpu",compute_type="int8",intra_threads=2)
    def many(self, texts):
        output=[]; batches=[]; counts=[]
        for text in texts:
            tokens=self.sp.encode(text,out_type=str)
            parts=[tokens[i:i+160] for i in range(0,len(tokens),160)]
            counts.append(len(parts));batches.extend(parts)
        decoded=[]
        for i in range(0,len(batches),16):
            results=self.model.translate_batch(batches[i:i+16],beam_size=3,max_decoding_length=512)
            for r in results:
                hyp=r.hypotheses[0]
                zh=self.sp.decode(hyp).replace("▁"," ").strip()
                if not zh or len(hyp)>=511 or not re.search(r"[\u3400-\u9fff]",zh): raise ValueError("Incomplete model output")
                decoded.append(zh)
        pos=0
        for count in counts:
            output.append(" ".join(decoded[pos:pos+count]));pos+=count
        return output
