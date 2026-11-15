/*
Post-reset verification for IntelliCareX / intellicarex_test.
READ ONLY. Run the entire script in pgAdmin after the reset succeeds.
*/
WITH active AS (
    SELECT a.patient_id, a.bed_id
    FROM public.admissions a
    WHERE lower(trim(a.status)) = 'admitted'
      AND a.discharge_time IS NULL
),
issues AS (
    SELECT
        'PATIENT_WITH_MULTIPLE_ACTIVE_ADMISSIONS' AS issue,
        count(*)::bigint AS affected_records
    FROM (
        SELECT patient_id
        FROM active
        GROUP BY patient_id
        HAVING count(*) > 1
    ) x
    UNION ALL
    SELECT
        'BED_WITH_MULTIPLE_ACTIVE_ADMISSIONS',
        count(*)::bigint
    FROM (
        SELECT bed_id
        FROM active
        GROUP BY bed_id
        HAVING count(*) > 1
    ) x
    UNION ALL
    SELECT
        'BED_STATUS_DOES_NOT_MATCH_ADMISSIONS',
        count(*)::bigint
    FROM public.beds b
    WHERE
        (EXISTS (SELECT 1 FROM active a WHERE a.bed_id = b.id)
         AND lower(trim(b.status)) <> 'occupied')
        OR
        (NOT EXISTS (SELECT 1 FROM active a WHERE a.bed_id = b.id)
         AND lower(trim(b.status)) <> 'available')
)
SELECT issue, affected_records
FROM issues
ORDER BY issue;

/* Expected: all three affected_records values are 0. */
