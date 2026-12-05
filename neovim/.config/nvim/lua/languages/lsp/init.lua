local file_operations = require("languages.lsp.file_operations")

-- Debounce edits sent to servers and extend capabilities with file-operations support.
vim.lsp.config("*", {
	flags = { debounce_text_changes = 50 },
	capabilities = file_operations.capabilities,
})

-- winborder is already set globally (options.lua), so no explicit border here.
vim.api.nvim_create_autocmd("LspAttach", {
	group = vim.api.nvim_create_augroup("lsp_attach_defaults", { clear = true }),
	callback = function(event)
		-- jdtls registers inlay hints dynamically after `initialized`, so its static
		-- `server_capabilities.inlayHintProvider` stays nil. Enable unconditionally:
		-- Neovim attaches the capability when the server registers the method.
		vim.lsp.inlay_hint.enable(true, { bufnr = event.buf })
		-- Keep autocomplete to LSP results in code buffers; buffer words add
		-- duplicates and low-value matches.
		vim.bo[event.buf].complete = "o"
	end,
})
