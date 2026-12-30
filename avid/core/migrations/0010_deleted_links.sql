-- M9: what sending deletions needs.
--
-- 'here': the reader deleted the highlight in Avid and the server is still to be told.
-- 'everywhere': the server has it deleted too. Otherwise ''; also for a highlight deleted
-- before this, when deleting one said nothing to the server.
ALTER TABLE annotation_links ADD COLUMN deleted TEXT NOT NULL DEFAULT '';
