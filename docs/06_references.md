# 06 · References

✓ = consulted and confirmed while preparing this project (Microsoft Learn, November 2026). Fabric changes
monthly, so re-check anything you rely on (the master prompt requires this).

## Fabric platform
- ✓ Runtime 2.0 (Spark 4.1, Delta 4.2, Python 3.13, Java 21): https://learn.microsoft.com/fabric/data-engineering/runtime-2-0
- ✓ Runtime comparison and lifecycle: https://learn.microsoft.com/fabric/data-engineering/runtime
- ✓ Runtime 1.3 → 2.0 migration guide: https://learn.microsoft.com/fabric/data-engineering/runtime-2-0-migration-guide
- ✓ Choosing a notebook kernel (Delta compatibility of Python engines): https://learn.microsoft.com/fabric/data-engineering/fabric-notebook-selection-guide
- ✓ Lakehouse schemas: https://learn.microsoft.com/fabric/data-engineering/lakehouse-schemas
- ✓ NotebookUtils lakehouse utilities: https://learn.microsoft.com/fabric/data-engineering/notebookutils/notebookutils-lakehouse
- ✓ NotebookUtils variable library utilities: https://learn.microsoft.com/fabric/data-engineering/notebookutils/notebookutils-variable-library
- ✓ Materialized lake views (overview, SQL reference, data quality, DQ report, tutorial):
  https://learn.microsoft.com/fabric/data-engineering/materialized-lake-views/overview-materialized-lake-view ·
  https://learn.microsoft.com/fabric/data-engineering/materialized-lake-views/create-materialized-lake-view ·
  https://learn.microsoft.com/fabric/data-engineering/materialized-lake-views/data-quality ·
  https://learn.microsoft.com/fabric/data-engineering/materialized-lake-views/data-quality-reports ·
  https://learn.microsoft.com/fabric/data-engineering/materialized-lake-views/tutorial
- ✓ Environment Git integration and definition:
  https://learn.microsoft.com/fabric/data-engineering/environment-git-and-deployment-pipeline ·
  https://learn.microsoft.com/rest/api/fabric/articles/item-management/definitions/environment-definition

## Data Factory
- ✓ Activity overview: https://learn.microsoft.com/fabric/data-factory/activity-overview
- ✓ DataPipeline item definition (activity types and properties): https://learn.microsoft.com/rest/api/fabric/articles/item-management/definitions/datapipeline-definition
- ✓ CI/CD for pipelines (known limitations): https://learn.microsoft.com/fabric/data-factory/cicd-pipelines
- ✓ Run, schedule and event-trigger pipelines: https://learn.microsoft.com/fabric/data-factory/pipeline-runs
- ✓ Event-driven pipelines with OneLake events: https://learn.microsoft.com/fabric/real-time-hub/tutorial-build-event-driven-data-pipelines
- ✓ Variable library + pipelines: https://learn.microsoft.com/fabric/data-factory/variable-library-integration-with-data-pipelines

## AI and data science
- ✓ AI Functions overview (prerequisites: paid F2+): https://learn.microsoft.com/fabric/data-science/ai-functions/overview
- ✓ `ai.analyze_sentiment` (PySpark): https://learn.microsoft.com/fabric/data-science/ai-functions/pyspark/analyze-sentiment
- ✓ AI functions in Warehouse and SQL endpoint: https://learn.microsoft.com/fabric/data-warehouse/ai-functions
- ✓ Create a data agent (paid F2+): https://learn.microsoft.com/fabric/data-science/how-to-create-data-agent
- ✓ Copilot licensing (not on trial): https://learn.microsoft.com/power-bi/create-reports/copilot-enable-power-bi

## Power BI
- ✓ Direct Lake overview, how it works, development, security:
  https://learn.microsoft.com/fabric/fundamentals/direct-lake-overview ·
  https://learn.microsoft.com/fabric/fundamentals/direct-lake-how-it-works ·
  https://learn.microsoft.com/fabric/fundamentals/direct-lake-develop ·
  https://learn.microsoft.com/fabric/fundamentals/direct-lake-security-integration
- ✓ PBIP report folder and PBIR format: https://learn.microsoft.com/power-bi/developer/projects/projects-report
- ✓ Report item definition: https://learn.microsoft.com/rest/api/fabric/articles/item-management/definitions/report-definition
- PBIR JSON schemas: https://github.com/microsoft/json-schemas/tree/main/fabric/item/report/definition
- PBIP semantic model folder (TMDL): https://learn.microsoft.com/power-bi/developer/projects/projects-dataset
- ✓ Dashboards from reports and data alerts:
  https://learn.microsoft.com/power-bi/create-reports/service-dashboard-create ·
  https://learn.microsoft.com/power-bi/create-reports/service-set-data-alerts
- ✓ Scorecards and goals: https://learn.microsoft.com/power-bi/create-reports/service-goals-create
- ✓ Scorecard Hierarchies removal (February 2026 update): https://learn.microsoft.com/power-bi/fundamentals/desktop-latest-update-archive

## CI/CD and governance
- ✓ Git integration supported items: https://learn.microsoft.com/fabric/cicd/git-integration/intro-to-git-integration
- ✓ Git source-code format: https://learn.microsoft.com/fabric/cicd/git-integration/source-code-format
- ✓ Deployment pipelines supported items: https://learn.microsoft.com/fabric/cicd/deployment-pipelines/intro-to-deployment-pipelines
- ✓ Fabric CI/CD concepts and best practices: https://learn.microsoft.com/fabric/fundamentals/understand-best-practices-fabric-cicd
- ✓ Notebook source control and deployment (auto-binding): https://learn.microsoft.com/fabric/data-engineering/notebook-source-control-deployment
- ✓ fabric-cicd library and tutorials:
  https://learn.microsoft.com/rest/api/fabric/articles/fabric-ci-cd ·
  https://learn.microsoft.com/fabric/cicd/tutorial-fabric-cicd-local ·
  https://learn.microsoft.com/fabric/cicd/tutorial-end-to-end-automation
- ✓ Variable library overview and item-reference type:
  https://learn.microsoft.com/fabric/cicd/variable-library/variable-library-overview ·
  https://learn.microsoft.com/fabric/cicd/variable-library/item-reference-variable-type
- ✓ OneLake events in Real-Time hub: https://learn.microsoft.com/fabric/real-time-hub/create-streams-fabric-onelake-events
- ✓ AzCopy with OneLake: https://learn.microsoft.com/fabric/onelake/onelake-azcopy
- Fabric CLI: https://microsoft.github.io/fabric-cli/

## AI-assisted development
- ✓ Skills for Fabric (overview, install for Claude Code): https://learn.microsoft.com/fabric/fundamentals/skills-for-fabric-overview ·
  https://learn.microsoft.com/fabric/fundamentals/skills-for-fabric-install · repo https://github.com/microsoft/skills-for-fabric

## Data source
- Inside Airbnb (data source, licence CC BY 4.0, occupancy-model assumptions): http://insideairbnb.com/ ·
  http://insideairbnb.com/data-assumptions
- Kaggle mirror "Seattle Airbnb Open Data" (same 2016-01-04 scrape).
