# 거래 파일 여섯 개의 추적 상태와 재확인 방법 (이슈 #64)

거래 목록(`orange-trades-*.tsv.gz`) 여섯 개는 합계 약 108MB다. 사용자 결정(2026-12-08)에 따라 15분봉과 1시간봉 파일 네 개는 마지막 커밋에서 git 추적을 해제했고 `.gitignore`에 더했다. 파일은 작업자의 디스크에 남아 있고, 4시간봉 파일 두 개는 추적한 채로 둔다. 이전 커밋은 다시 쓰지 않았다.

| 파일 | 바이트 | sha256 | main에 있는가 |
|---|---|---|---|
| orange-trades-is-15m.tsv.gz | 52658254 | 145c61c0788952a7815ba1a13928cfdf05969d61c09e29cffaa0fd45cf862f2e | 없음(PR의 커밋 기록에만 있음) |
| orange-trades-is-1h.tsv.gz | 13007147 | 15440cfafc57bdc6b5ef7a182ed47f4a83ca9509a102bbf55f630d5712be824e | 없음(PR의 커밋 기록에만 있음) |
| orange-trades-is-4h.tsv.gz | 3230443 | ec56f1cbb776270c660cad6184571d4c2cc8844f870b53da2df7cb6ed5e5d49a | 있음 |
| orange-trades-oos-15m.tsv.gz | 33928403 | c9b1f6dffcbd3cd29adce5964c53ff89d8bce5ce64af7881a5b2833682a297b0 | 없음(PR의 커밋 기록에만 있음) |
| orange-trades-oos-1h.tsv.gz | 8409490 | 4c7132f769cf2047a0feae0667df9483b05662f8599ef34fc7491e78023ec1f4 | 없음(PR의 커밋 기록에만 있음) |
| orange-trades-oos-4h.tsv.gz | 2165861 | 4e735c57b7d2530dc8246f6cd585588fe9e5c07bae2d11d32beaf0a0af568f2a | 있음 |

## 재확인(`verify`, `explore`)은 커밋 cc8a3a1에서 한다

표본 외 관문(`reader_for_rerun`)은 두 가지를 확인한다. 하나는 선택 기록의 모든 결과 파일(15분봉과 1시간봉 거래 파일 포함)이 git으로 추적되고 head와 같은가이고, 다른 하나는 개봉 기록의 `head_commit`(aaa2c06)이 head의 조상인가이다. 네 파일을 추적 해제한 마지막 커밋과 squash 병합 뒤의 main에서는 앞의 확인이 실패한다. 따라서 재확인은 여섯 파일이 모두 추적된 커밋 `cc8a3a1`을 체크아웃해서 하고, 이 커밋은 PR의 커밋 기록에서 받는다(`git fetch origin pull/<PR 번호>/head` 뒤 `git checkout cc8a3a1`). 캐시(`var/research/orange/`)는 `python -m orange cache`로 다시 만든다. 받은 파일이 위 표의 sha256과 같은지로 거래 파일을 대조할 수 있다.
