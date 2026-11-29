local virtualtext
vim.keymap.set("i", "<Tab>", function()
	if vim.snippet.active({ direction = 1 }) then
		vim.snippet.jump(1)
	elseif vim.fn.pumvisible() == 1 and vim.fn.complete_info({ "selected" }).selected >= 0 then
		vim.api.nvim_feedkeys(vim.keycode("<C-y>"), "n", false)
	elseif virtualtext and virtualtext.action.is_visible() then
		virtualtext.action.accept()
	else
		vim.api.nvim_feedkeys(vim.keycode("<Tab>"), "n", false)
	end
end, { desc = "Accept snippet, completion, or inline suggestion" })

-- Add before the toggle so :NvimClean keeps minuet while autocomplete is disabled.
vim.pack.add({ "https://github.com/milanglacier/minuet-ai.nvim" }, { confirm = false })

local config = require("config")
if not config.ENABLE_AI_AUTOCOMPLETE then
	return
end

require("minuet").setup({
	provider = "openai_fim_compatible",
	n_completions = 1,
	context_window = 512,
	debounce = 150,
	throttle = 250,
	request_timeout = 10,
	provider_options = {
		openai_fim_compatible = {
			name = "Ollama",
			-- Minuet requires a bearer value; Ollama ignores it.
			api_key = function() return "ollama" end,
			end_point = "http://localhost:11434/v1/completions",
			model = config.AUTOCOMPLETE_MODEL,
			optional = { max_tokens = 56, temperature = 0 },
		},
	},
	virtualtext = { auto_trigger_ft = { "*" }, show_on_completion_menu = true },
})
virtualtext = require("minuet.virtualtext")
