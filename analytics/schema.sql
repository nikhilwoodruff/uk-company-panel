CREATE TABLE IF NOT EXISTS counts (
  day TEXT NOT NULL, event TEXT NOT NULL, country TEXT NOT NULL,
  source TEXT NOT NULL, device TEXT NOT NULL, measure TEXT NOT NULL,
  minimum INTEGER NOT NULL, hits INTEGER NOT NULL,
  PRIMARY KEY (day,event,country,source,device,measure,minimum)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS purposes (
  day TEXT NOT NULL, description TEXT NOT NULL,
  PRIMARY KEY (day,description)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS downloads (
  day TEXT PRIMARY KEY, cumulative INTEGER NOT NULL
) WITHOUT ROWID;
