-- Step 1: Explicit proposal action tracking on spec_entries ('add', 'replace', 'remove', 'reject_branch')
ALTER TABLE spec_entries ADD COLUMN action TEXT NOT NULL DEFAULT 'add';

-- Backfill existing replacement proposals
UPDATE spec_entries
SET action = 'replace'
WHERE status = 'proposed' AND target_entry_id IS NOT NULL;
