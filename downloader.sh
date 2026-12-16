
#!/usr/bin/env bash

set -uo pipefail

cd "$(dirname "$0")"

FAILED=()

# Формат: номер суры | URL аудиозаписи
while IFS='|' read -r chapter recording_url; do

    # Пропускаем пустые строки
    [[ -z "$chapter" ]] && continue

    echo ""
    echo "======================================"
    echo "Начинаем обработку суры $chapter"
    echo "======================================"

    if .venv/bin/python align.py align \
        --chapter "$chapter" \
        --recording-url "$recording_url"; then

        echo "Сура $chapter успешно обработана!"

    else

        echo "ОШИБКА при обработке суры $chapter"
        FAILED+=("$chapter")

    fi

done <<'EOF'
1|https://download.com/sura/1
2|https://download.com/sura/2
...
EOF

echo ""
echo "======================================"
echo "ОБРАБОТКА ЗАВЕРШЕНА"
echo "======================================"

if [ ${#FAILED[@]} -gt 0 ]; then
    echo "Суры с ошибками: ${FAILED[*]}"
else
    echo "Все суры успешно обработаны!"
fi
