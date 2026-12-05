vim.diagnostic.config({
	-- Errors render above the line (see below); keep the rest inline.
	virtual_text = { severity = { min = vim.diagnostic.severity.WARN } },
	underline = false, -- Mark diagnostics with signs and messages only, not underlines.
	update_in_insert = true, -- Keep diagnostic displays current while typing.
	severity_sort = true, -- Show the most severe diagnostic first on each line.
	signs = {
		text = {
			[vim.diagnostic.severity.ERROR] = " ",
			[vim.diagnostic.severity.WARN] = " ",
			[vim.diagnostic.severity.HINT] = "󰠠 ",
			[vim.diagnostic.severity.INFO] = " ",
		},
	},
	float = { source = "always", header = "", prefix = "" },
	jump = {
		on_jump = function(_, bufnr)
			vim.diagnostic.open_float({ bufnr = bufnr, scope = "cursor", focus = false })
		end,
	},
})

-- Neovim's built-in virtual_lines handler always draws below a line. Render
-- errors above instead, so a long message does not shift code sideways.
local errors_above = vim.api.nvim_create_namespace("diagnostic_errors_above")

local function render_errors_above(bufnr)
	if not vim.api.nvim_buf_is_valid(bufnr) then
		return
	end
	vim.api.nvim_buf_clear_namespace(bufnr, errors_above, 0, -1)

	-- LSP can publish diagnostics for lines that no longer exist after an edit.
	local line_count = vim.api.nvim_buf_line_count(bufnr)
	local by_line = {}
	for _, diagnostic in ipairs(vim.diagnostic.get(bufnr, { severity = vim.diagnostic.severity.ERROR })) do
		if diagnostic.lnum < line_count then
			by_line[diagnostic.lnum] = by_line[diagnostic.lnum] or {}
			table.insert(by_line[diagnostic.lnum], diagnostic)
		end
	end

	for lnum, diagnostics in pairs(by_line) do
		local virt_lines = {}
		for _, diagnostic in ipairs(diagnostics) do
			table.insert(virt_lines, { { diagnostic.message, "DiagnosticError" } })
		end
		vim.api.nvim_buf_set_extmark(bufnr, errors_above, lnum, 0, {
			virt_lines = virt_lines,
			virt_lines_above = true,
		})
	end
end

vim.api.nvim_create_autocmd("DiagnosticChanged", {
	group = vim.api.nvim_create_augroup("diagnostic_errors_above", { clear = true }),
	callback = function(event)
		render_errors_above(event.buf)
	end,
})

require("languages.lsp")
require("languages.keymaps")
require("languages.python")
require("languages.java")
require("languages.go")
require("languages.docker")
require("languages.json")
require("languages.yaml")
require("languages.bash")
require("languages.lua")
require("languages.markdown")
