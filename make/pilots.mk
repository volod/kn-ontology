# Offline producer pilots that replay fixtures from other repositories.
##@ Producer Pilots

.PHONY: prototype-ramble-session-space pilot-nadra-books-and-texts pilot-ss-video-observations \
	pilot-fl-op-plan-revisions evaluate-arxiv-int-adapter

FIXTURES := $(PROJECT_ROOT)/tests/fixtures

prototype-ramble-session-space: ## Publish synthetic Ramble views under DATA_DIR/ramble/RUN_ID
	$(call devtools_run,ramble_session,ramble)

pilot-nadra-books-and-texts: ## Replay the Nadra books and texts pilot under DATA_DIR/nadra/RUN_ID
	$(call devtools_run,nadra.run,nadra)

pilot-ss-video-observations: ## Replay a verified ss-video fixture under DATA_DIR/ss-video/RUN_ID
	$(call devtools_run,ss_video.run,ss-video,--fixture "$(FIXTURES)/ss-video")

pilot-fl-op-plan-revisions: ## Replay the fl-op planning fixture under DATA_DIR/fl-op/RUN_ID
	$(call devtools_run,fl_op.run,fl-op,--archive "$(FIXTURES)/fl-op")

evaluate-arxiv-int-adapter: ## Run the arxiv-int interchange trial under DATA_DIR/arxiv-int/RUN_ID
	$(call devtools_run,arxiv_int.run,arxiv-int,--archive "$(FIXTURES)/arxiv-int")
