# API 출처 확인 기록 (2026-11-19, Chrome으로 상세 페이지 확인)

data.go.kr 의 세 데이터는 모두 "API 유형: LINK" 이며, 실제 API는 **문화공공데이터광장(culture.go.kr, 한국문화정보원 KCISA)** 에서 제공된다.
따라서 인증키도 문화공공데이터광장 키(36자 UUID 형식)를 쓴다.

| # | 데이터 | data.go.kr | 문화공공데이터광장 상세 | 요청주소 | .env 키 |
|---|---|---|---|---|---|
| ① | 올림픽공원 공연정보 | 3037877 | openapiView.do?id=96 | `https://api.kcisa.kr/openapi/service/rest/meta/KSCperf` | KEY_EVENTS |
| ② | 2025 차량입출차·공연·날씨 연계 | 15164822 | openapiView.do?id=675 | `https://api.kcisa.kr/openapi/API_CPM_009/request` | KEY_LINKED |
| ③ | 2025 입출차정보(전체구역) | 15159093 | openapiView.do?id=659 | `https://api.kcisa.kr/openapi/API_CPM_008/request` | KEY_PARKING |

공통 요청인자: `serviceKey`(필수), `numOfRows`(선택), `pageNo`(선택). 그 밖의 조회 조건은 명세에 없음.
결과코드: `0000` 정상, `F2013` 서비스 주소 호출 실패, `9999` 서비스 점검중.
상세 페이지에 한 페이지 최대 건수와 일일 호출 한도는 적혀 있지 않음 → 1페이지 호출로 확인 필요.

## 출력 필드

- ① KSCperf (데이터 수정일 2024-09-13): title, alternativeTitle, creator, regDate, collectionDb, subjectCategory, subjectKeyword, extent, description, spatial, temporalCoverage, person, language, sourceTitle, rights, copyrightOthers, uci, contributor
  - 시작일·종료일 전용 필드가 없음. 기간·시각은 temporalCoverage 나 description 안에 있을 가능성.
- ② API_CPM_009 (데이터 수정일 2025-12-31): TITLE, URL, LOCAL_ID, ISSUED_DATE, DESCRIPTION, COLLECTED_DATE, REG_DT
  - 값이 DESCRIPTION 한 칸에 문자열로 들어 있음. 예: `주차대수:19,방문객:57, 기온:-3.4, 풍향:3.6, 강수량:, 습도:27,휴일:,공연명:,공연관람객수:0`
  - ISSUED_DATE 가 시각 단위(예: 2025-12-31 14:00:00).
- ③ API_CPM_008 (데이터 수정일 2025-12-07): TITLE, URL, LOCAL_ID, ISSUED_DATE, DESCRIPTION, SUB_DESCRIPTION, COLLECTED_DATE, REG_DT
  - DESCRIPTION 예: `입구:남2문입구#2, 입차시간:2025-12-07 16:08:25, 출구:남2문출구#1, 출차시간:2025-12-07 20:08:35`
  - 별도 "주차구역" 필드는 없고 입구·출구 게이트명만 있음. LOCAL_ID 예: `B050-2411224`.

## 1페이지 호출 결과 (2026-11-19, numOfRows=1000, 각 1회)

| # | resultCode | 받은 행 | totalCount | 비고 |
|---|---|---|---|---|
| ① 공연정보 | 0000 | 1,000 | 2,502 | numOfRows=1000 그대로 반영됨 |
| ② 연계 | 0000 | 1,000 | 2,419,028 | 안내 건수 7,803과 다름. 2,411,225(③)+7,803 = 2,419,028 과 정확히 일치 |
| ③ 입출차 | 0000 | 1,000 | 2,411,225 | 1페이지 응답에 약 2분 걸림(재시도 여부는 기록되지 않음) |

- ① temporalCoverage 는 대부분 시작 시각만 있음(예: 19:00). 공연 날짜 필드는 없고 description 본문 안에만 있음. regDate 는 모두 2025-01-02(적재일).
- ② 1페이지는 모두 "입출차정보(추가정보)" 행(LOCAL_ID 3623~5593, 2025-06-01~08-22, 1시간 단위). 방문객 = 주차대수×3 인 행이 67%.
  공연명에 쉼표가 들어가면 DESCRIPTION 을 쉼표로 나눌 때 깨짐 → 파싱 시 "공연명:" 과 ",공연관람객수:" 사이를 통째로 잘라야 함.
- ③ 1페이지는 정렬되어 있지 않음(2025-07~08 섞임). LOCAL_ID 접두 B050, 게이트 입구 12종·출구 15종(CMB 포함). 출차시간 결측 0, 음수 체류 1건, 24시간 초과 7건.

## ② 수집 완료 (2026-11-19)
- 8페이지(1,000행씩)로 7,803건 수집. LOCAL_ID 1~7,803 중복 없음. 8페이지에 ③ 형식(입출차정보) 행 197개가 섞여 나옴 → ②·③이 한 테이블을 공유한다는 추정과 일치.
- 시도 27회(성공 8). 429·504 빈번.

## ③ 페이지 크기·정렬 확인 (2026-11-19)
- numOfRows=10000 정상(504 2회 후 성공, 응답 4.46MB, 2.2초) → 10000 확정, 예상 242페이지.
- 1페이지(10,000행): 입차 2025-07-01 06:19 ~ 2025-08-30 23:31, 7월 1,462 / 8월 8,538
- 2페이지(10,000행): 입차 2025-07-01 05:51 ~ 2025-08-30 23:19, 7월 231 / 8월 9,769
- 페이지 안에서는 날짜순이 아님. 다만 두 페이지 모두 7~8월 행만 있어 기간별로 묶여 있는 것으로 보임.

## ④ 올림픽공원 대관정보
- data.go.kr 15015212 → 문화공공데이터광장 openapiView.do?id=353
- 요청주소 `https://api.kcisa.kr/openapi/service/rest/meta12/getKSCD0803`, 요청인자 serviceKey·numOfRows·pageNo
- 출력: title, alternativeTitle, creator, regDate, collectionDb, subjectCategory, subjectKeyword, extent, description, spatial, temporalCoverage, person, language, sourceTitle, referenceIdentifier, rights, copyrightOthers, url, contributor
- 데이터 수정일 2022-07-09, 갱신주기 연간. 샘플은 2013년 행사, regDate 2021-12-27.
- KEY_EVENTS 로 호출 → HTTP 401. 키는 API별로 따로 발급되는 것으로 보임 → 별도 활용신청 필요.

## ⑤ KOPIS (공연예술통합전산망) — kopis.or.kr/por/cs/openapi
- 인증키 필요(1인 1개, PC에서 발급신청). 쿼리 제한 있음(개발가이드 참고).
- 공연목록 `http://kopis.or.kr/openApi/restful/pblprfr`
  - 필수: service, stdate, eddate, cpage, rows(최대 100). 선택: shprfnm, shprfnmfct(공연시설명), shcate, prfplccd(공연장코드), signgucode(서울=11), signgucodesub, kidstate, prfstate, openrun, afterdate
  - 결과코드 05 "최대 31일까지 조회가능", 06 "최대 조회수는 100건까지"
  - 출력: mt20id, prfnm, prfpdfrom, prfpdto, fcltynm, poster, area, genrenm, openrun, prfstate
- 공연상세 `http://kopis.or.kr/openApi/restful/pblprfr/{mt20id}`
  - 출력에 mt10id(공연시설ID), mt13id(공연장ID), dtguidance(공연시간, 예: "화요일 ~ 금요일(20:00), 토요일(15:00,17:30,20:00)"), prfruntime, prfpdfrom/prfpdto 등
- 공연시설목록·공연시설상세 API 도 있음(세부는 미확인).

## ⑤ KOPIS 조회 결과 (2026-11-19, 시도 57회 실패 0)
- 공연목록의 fcltynm 은 "올림픽공원"으로만 나옴. 세부 공연장은 공연상세의 fcltynm·mt13id 로 구분:
  FC001247-01 KSPO DOME(체조경기장) / -02 티켓링크 라이브 아레나(핸드볼경기장) / -03 올림픽홀 / -04 뮤즈라이브 / -05 우리금융아트홀(역도경기장). mt10id=FC001247(올림픽공원)
- 공연시설명 검색 "KSPO"·"핸드볼"·"티켓링크 라이브 아레나"·"우리금융아트홀"·"88잔디마당"은 0건, "올림픽"으로만 잡힘.
- 2025-07: KOPIS 올림픽공원 12건(뮤즈라이브 1, 우리금융아트홀 아동극 1 포함). ② 7월 공연 5개는 모두 KOPIS에 있음.

## ② 공연명 시간대 규칙 (KOPIS 2025-07 대조)
- 14개 공연-일 중 13개: ② 공연명 시간대 = KOPIS 회차 시작 1시간 전 ~ 시작 3시간 후 (5개 시간대). 19:30 시작은 19~22시(4개).
- 즉 ② 공연명 시간대는 실측이 아니라 "시작 −1h ~ +3h" 규칙으로 붙은 것으로 보임.
