"""Bundle the Godot 4.6 Web Playtest export for direct offline opening."""

import base64
import gzip
import json
from pathlib import Path


def data_url(data, mime_type):
    return f"data:{mime_type};base64,{base64.b64encode(data).decode('ascii')}"


def main():
    exports = Path(__file__).resolve().parents[1] / "exports"
    web = exports / "web"
    assets = {}
    for name, mime_type in (
        ("index.wasm", "application/wasm"),
        ("index.pck", "application/octet-stream"),
    ):
        data = (web / name).read_bytes()
        assets[name] = {
            "gzip": data_url(gzip.compress(data, mtime=0), "application/gzip"),
            "mimeType": mime_type,
            "size": len(data),
        }
    worklets = {
        name: data_url((web / name).read_bytes(), "text/javascript")
        for name in ("index.audio.worklet.js", "index.audio.position.worklet.js")
    }

    loader = """
(() => {
    const assets = new Map(Object.entries(EMBEDDED_ASSETS));
    const worklets = new Map(Object.entries(EMBEDDED_WORKLETS));
    const filename = (url) => new URL(url, document.baseURI).pathname.split('/').pop();
    const fetchResource = window.fetch.bind(window);

    window.fetch = async (input, options) => {
        const asset = assets.get(filename(input instanceof Request ? input.url : input));
        if (!asset) return fetchResource(input, options);

        const compressed = await fetchResource(asset.gzip);
        const body = compressed.body.pipeThrough(new DecompressionStream('gzip'));
        return new Response(body, {
            headers: { 'Content-Type': asset.mimeType, 'Content-Length': String(asset.size) },
        });
    };

    if (globalThis.Worklet) {
        const addModule = Worklet.prototype.addModule;
        Worklet.prototype.addModule = function (url, options) {
            return addModule.call(this, worklets.get(filename(url)) ?? url, options);
        };
    }

    // Godot probes for PWA updates even with the PWA preset option disabled.
    if (location.protocol === 'file:' && navigator.serviceWorker) {
        navigator.serviceWorker.getRegistration = async () => undefined;
    }
})();
""".replace("EMBEDDED_ASSETS", json.dumps(assets)).replace(
        "EMBEDDED_WORKLETS", json.dumps(worklets)
    )

    html = (web / "index.html").read_text(encoding="utf-8")
    engine = (web / "index.js").read_text(encoding="utf-8")
    script_tag = '<script src="index.js"></script>'
    splash_tag = 'src="index.png"'
    if html.count(script_tag) != 1 or html.count(splash_tag) != 1 or "</script" in engine.lower():
        raise ValueError("Unexpected Godot Web shell. Re-export with the Web Playtest preset.")

    splash = data_url((web / "index.png").read_bytes(), "image/png")
    html = html.replace(splash_tag, f'src="{splash}"')
    html = html.replace(script_tag, f"<script>\n{loader}\n{engine}\n</script>")
    (exports / "sacrifice-playtest.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
