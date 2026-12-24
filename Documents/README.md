# RePairLink – Project Documents

Final submission documents for **RePairLink: Smart Repair & Service Management Platform**
(C-Clarke International Institute of Digital Sciences, Physical Group 04, supervisor Darshana Kalubowila).

Each document is provided as an editable Word file (`.docx`) and a PDF.

| # | Document | Files |
| --- | --- | --- |
| 1 | Approved project proposal (problem statement, solution, objectives, scope) | [PDF](01_Approved_Project_Proposal.pdf) |
| 2 | Work Breakdown Structure (tasks, assignments, timeline, milestones) | [PDF](02_Work_Breakdown_Structure.pdf) · [Word](02_Work_Breakdown_Structure.docx) |
| 3 | Software Requirements Specification | [PDF](03_Software_Requirements_Specification.pdf) · [Word](03_Software_Requirements_Specification.docx) |
| 4 | Database design – ER diagram | [PDF](04_Database_Design_ER_Diagram.pdf) · [Word](04_Database_Design_ER_Diagram.docx) |
| 5 | API documentation | [PDF](05_API_Documentation.pdf) · [Word](05_API_Documentation.docx) |
| 6 | Test documentation (test plan, cases and results) | [PDF](06_Test_Documentation.pdf) · [Word](06_Test_Documentation.docx) |
| 7 | User manual (customers, providers, admins) | [PDF](07_User_Manual.pdf) · [Word](07_User_Manual.docx) |

## Supporting files

| File | Contents |
| --- | --- |
| [ER_Diagram.png](ER_Diagram.png) | Full ER diagram (all entities, attributes, PK/FK, cardinality), high resolution |
| [ER_Diagram_Overview.png](ER_Diagram_Overview.png) | Relationship overview (entities and cardinality only) |
| [ER_Diagram.mmd](ER_Diagram.mmd) | Mermaid source of the ER diagram (renders on GitHub, editable) |
| [database_schema.sql](database_schema.sql) | SQL schema generated from the Alembic migrations |
| [openapi.json](openapi.json) | OpenAPI 3 specification of the backend API |

## Source code

| Repository | Contents |
| --- | --- |
| [RePairLink_Backend](https://github.com/CCGP-004/RePairLink_Backend) | Main project repository: FastAPI backend, database migrations and scripts, and these documents |
| [RePairLink_Frontend](https://github.com/CCGP-004/RePairLink_Frontend) | Angular frontend for customers, service providers and administrators |

Setup and run instructions are in each repository's `README.md` and in section 6 of the user manual.
While the backend runs, live API documentation is at http://localhost:8000/docs.
