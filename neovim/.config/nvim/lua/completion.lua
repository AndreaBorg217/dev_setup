vim.keymap.set("i", "<CR>", function()
	if vim.fn.pumvisible() == 1 and vim.fn.complete_info({ "selected" }).selected >= 0 then
		return "<C-y>"
	end
	return "<CR>"
end, { desc = "Accept selected completion or insert newline", expr = true })

-- Native completion merges servers in response order, so instant snippet replies would lead the menu.
-- Rank in-scope symbols first, library types and keywords second, snippets last, then the server's
-- sortText. Applied to every enable call because a buffer keeps the cmp from whichever client
-- enables completion first.
local kinds = vim.lsp.protocol.CompletionItemKind
local symbol_kinds = {
	[kinds.Variable] = true,
	[kinds.Field] = true,
	[kinds.Property] = true,
	[kinds.Constant] = true,
	[kinds.EnumMember] = true,
	[kinds.Value] = true,
	[kinds.Method] = true,
	[kinds.Function] = true,
	[kinds.Constructor] = true,
	[kinds.TypeParameter] = true,
}

-- sortText is a string. ty sends unpadded numbers ("2", "10"), which compare
-- wrongly as strings, so pad the numeric prefix before comparing.
local function sort_key(item, entry)
	local sort_text = item.sortText
	if sort_text and sort_text ~= "" then
		local number, rest = sort_text:match("^(%d+)(.*)$")
		if number then
			return string.format("%012d%s", tonumber(number), rest)
		end
		return sort_text
	end
	return item.label or entry.word or ""
end

local function rank(entry)
	local item = vim.tbl_get(entry, "user_data", "nvim", "lsp", "completion_item") or {}
	-- Items that would add an import come from a library, even when the server
	-- labels them Variable/Constant/Function.
	local needs_import = item.additionalTextEdits and #item.additionalTextEdits > 0
	local tier = 1
	if item.kind == kinds.Snippet then
		tier = 2
	elseif symbol_kinds[item.kind] and not needs_import then
		tier = 0
	end
	return tier, sort_key(item, entry)
end

local function compare(a, b)
	local tier_a, text_a = rank(a)
	local tier_b, text_b = rank(b)
	if tier_a ~= tier_b then
		return tier_a < tier_b
	end
	return text_a < text_b
end

local enable = vim.lsp.completion.enable
---@diagnostic disable-next-line: duplicate-set-field
vim.lsp.completion.enable = function(enabled, client_id, bufnr, opts)
	opts = vim.tbl_extend("keep", opts or {}, { cmp = compare })
	return enable(enabled, client_id, bufnr, opts)
end

-- 'autocomplete' opens a menu on the first typed letter, and TextChangedI does not fire while a menu is
-- open, so later letters only filter that first list (jdtls omits unimported types such as KStream for "K").
-- Re-request on every typed word character, debounced; the delay also lets the character reach the buffer.
local word_timer = vim.uv.new_timer()
vim.api.nvim_create_autocmd("InsertCharPre", {
	group = vim.api.nvim_create_augroup("lsp_word_completion", { clear = true }),
	callback = function()
		if not vim.v.char:match("[%w_]") then
			return
		end

		word_timer:start(
			vim.o.autocompletedelay + 60,
			0,
			vim.schedule_wrap(function()
				-- get() does nothing while a menu is open, so close it first.
				if vim.fn.pumvisible() == 1 then
					vim.fn.complete(vim.fn.col("."), {})
				end
				vim.lsp.completion.get()
			end)
		)
	end,
})
