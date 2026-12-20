-- Publication year and author sort name for sorting; each library's grouping and sort.

ALTER TABLE books ADD COLUMN year INTEGER;
ALTER TABLE books ADD COLUMN author_sort TEXT NOT NULL DEFAULT '';

ALTER TABLE libraries ADD COLUMN group_by TEXT NOT NULL DEFAULT 'none'
    CHECK (group_by IN ('none', 'author', 'series', 'tags', 'language'));
ALTER TABLE libraries ADD COLUMN sort_by TEXT NOT NULL DEFAULT 'title'
    CHECK (sort_by IN ('title', 'author', 'series', 'year_desc', 'year_asc'));
