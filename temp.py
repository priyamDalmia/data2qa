#    cd /Users/dalmia/Developer/data2qa
#    echo "=== validate-fixture (M0-S1 still works) ==="
#    uv run data2qa validate-fixture tests/fixtures/golden/canonical_document.json
#    echo
#    echo "=== register-source (real PDF + metadata fixture) ==="
#    uv run data2qa register-source "data/raw/manuals/403D-07.pdf" \
#        --metadata tests/fixtures/source/demo_manual.metadata.json \
#        --manifest outputs/m0-s2/source_manifest.json
#    echo
#    echo "=== validate-manifest ==="
#    uv run data2qa validate-manifest outputs/m0-s2/source_manifest.json
#    echo
#    echo "=== re-register same bytes -> idempotent (hash unchanged) ==="
#    uv run data2qa register-source "data/raw/manuals/403D-07.pdf" \
#        --metadata tests/fixtures/source/demo_manual.metadata.json \
#        --manifest outputs/m0-s2/source_manifest.json >/dev/null
#    uv run data2qa validate-manifest outputs/m0-s2/source_manifest.json
#    Exercise CLI end-to-end
