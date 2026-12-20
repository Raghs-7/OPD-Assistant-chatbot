-- Run on the disposable demonstration database after the browser tests.
-- Output is deliberately limited to assertions, never raw rows.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM clinical_records WHERE reviewed_at IS NOT NULL)
       OR NOT EXISTS (SELECT FROM audit_events WHERE action = 'report.pdf') THEN
        RAISE EXCEPTION 'Missing reviewed report or PDF audit event';
    END IF;
    IF EXISTS (SELECT FROM clinical_records
               WHERE length(ciphertext) < 32
               OR position(convert_to('Ravi', 'UTF8') in ciphertext) > 0
               OR position(convert_to('slurred speech', 'UTF8') in ciphertext) > 0)
       OR EXISTS (SELECT FROM users WHERE password_hash NOT LIKE '$argon2id$%') THEN
        RAISE EXCEPTION 'Protected storage assertion failed';
    END IF;
END
$$;
