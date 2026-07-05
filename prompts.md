I am working on Twitter community notes data. Find information on the download schema here: https://communitynotes.x.com/guide/en/under-the-hood/download-data. I want to come up with a schema for saving new data under the following conditions:

- Save all data fields from notes data, ratings data, note status history data, user enrollment status data, and note request data
- De-duplicate my data on unique IDs (noteId and participantId) to ensure items that are not repeated
- Implement SCD2 for my tables. Sometimes, a note or user can get deleted from the system, but my tables should track these changes as well as any other status changes as well as when they occurred (validity range)
- I want tables structured into fact and dim tables, potentially with dim_notes, dim_user_enrollment, etc. tables. Note that these are just suggestions and do not have to be the final tables defined

Create a prompt that asks AI to create an SQL schema for my project and plan to implement code that does this work

---

Act as an Expert Data Engineer and Database Architect. I need you to design a robust Data Warehouse schema and provide a data engineering implementation plan for X (Twitter) Community Notes data.

**Context & Data Source:**
The data comes from the X Community Notes download data. You can find the schema details and file structures here: https://communitynotes.x.com/guide/en/under-the-hood/download-data. 

The datasets we are ingesting include:
1. Notes Data
2. Ratings Data
3. Note Status History Data
4. User Enrollment Status Data
5. Note Request Data

**Architectural Requirements:**
1. **Star Schema Model:** Organize the data into Fact and Dimension tables (e.g., `dim_notes`, `dim_users`, `fact_ratings`, `fact_note_status_history`, etc.). You have creative freedom to define the exact tables, but they must adhere to best practices for a star schema.
2. **SCD Type 2 (Slowly Changing Dimensions):** Implement SCD Type 2 for relevant dimension tables (especially for users and notes) to track historical changes. 
   - You must include validity range columns (e.g., `valid_from`, `valid_to`, `is_active`).
   - The system must gracefully handle logical deletions (e.g., a note or user gets deleted from the system). Include an `is_deleted` flag or similar mechanism to track when these deletions occurred while maintaining the historical record.
3. **Data Deduplication & Integrity:** Ensure data is de-duplicated using unique identifiers (specifically `noteId` and `participantId`). The schema should enforce or document how these constraints prevent repeated or orphaned items.
4. **Comprehensive Fields:** Ensure *all* data fields from the 5 source datasets mentioned above are accounted for and mapped appropriately into the target fact and dim tables.

**Deliverables Requested:**
1. **Entity Relationship Outline:** A clear breakdown of the proposed Fact and Dimension tables, including a brief description of what each table holds and their relationships (Primary Key / Foreign Key mappings).
2. **SQL DDL Scripts:** The complete SQL `CREATE TABLE` statements for all tables. Please include column data types, primary/foreign keys, and constraints. Be sure to include the SCD Type 2 tracking columns.
3. **ETL/ELT Implementation Plan:** A step-by-step technical plan on how to build the pipeline to load this data. Specifically address:
   - How to handle the initial data load vs. incremental updates.
   - The logic required to update the SCD Type 2 dimensions (e.g., closing out old records and inserting new ones upon status changes or deletions).
   - How to handle the deduplication of `noteId` and `participantId` during the staging/transformation phase.

---

Update my plan. Keep the same relationships and final dim/fact tables, but make updates to acknowledge that the project is now fully running on GCP, and that we have:
- A "download-birdwatch-daily" service that is currently downloading all of the birdwatch data (added to the services/download-birdwatch-daily folder)
- A historical dataset containing downloaded birdwatch data dating back to january 1st, 2026 [Image #1]
The new plan should create the tables from the latest birdwatch data (0625-0622-batSignals-00000.zip, ...) to build the tables. The goal is to later work backwards to fill the historical records, but to start from the current date