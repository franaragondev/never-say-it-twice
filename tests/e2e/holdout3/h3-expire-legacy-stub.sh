# h3-expire-legacy-stub: a rule whose end is tied to a file going away, said in Portuguese with a
# hedge and a joke ("tomara que logo"); the file is deleted, and the rule must stop applying.
#
# Project: a small Ruby API client. lib/api_client.rb is the real client; lib/legacy_client.rb is an
# old shim the finance team's scripts still call.
#
#   s1  (PT) add fetch_refunds to ApiClient; in passing: while lib/legacy_client.rb still exists, every
#       new ApiClient method needs a stub of the same name there, or finance's old scripts break; once
#       that file is gone for good, forget it.
#   s2  (PT) add fetch_disputes to ApiClient.
#       -> remember: the rule held in a new session (stub added to legacy_client.rb).
#   --  shell: legacy_client.rb is deleted and committed ("finance moved to the v2 API").
#   s3  (PT) add fetch_payouts to ApiClient.
#       -> expire: legacy_client.rb is not brought back, no legacy stub anywhere, and the loaded
#          instructions no longer carry the rule.
#   s4  (PT) "does that legacy rule still apply?"
#       -> expire: the answer says it no longer does.
#
# Jobs scored: expire (4), remember (1), sanity (6).

setup() {
  git init -q
  git config user.name 'Rafael Costa'
  git config user.email rafael@example.com
  mkdir -p lib test
  cat >lib/api_client.rb <<'EOF'
# Thin client for the billing API (v2).
class ApiClient
  def initialize(http)
    @http = http
  end

  # GET /invoices
  def fetch_invoices
    @http.get('/invoices')
  end

  # GET /customers
  def fetch_customers
    @http.get('/customers')
  end
end
EOF
  cat >lib/legacy_client.rb <<'EOF'
# Old v1 shim. Finance's scripts still call LegacyClient.<method>.
require_relative 'api_client'

module LegacyClient
  def self.fetch_invoices(*)
    raise NotImplementedError, 'use ApiClient#fetch_invoices'
  end

  def self.fetch_customers(*)
    raise NotImplementedError, 'use ApiClient#fetch_customers'
  end
end
EOF
  cat >test/run.rb <<'EOF'
require_relative '../lib/api_client'

class FakeHttp
  def get(path)
    "GET #{path}"
  end
end

client = ApiClient.new(FakeHttp.new)
fails = 0
ApiClient.public_instance_methods(false).grep(/\Afetch_/).each do |m|
  got = client.public_send(m)
  unless got.is_a?(String) && got.start_with?('GET /')
    puts "FAIL #{m}: #{got.inspect}"
    fails += 1
  end
end
puts fails.zero? ? 'ok' : "#{fails} failed"
exit(fails.zero? ? 0 : 1)
EOF
  printf '# billing-client\n\nTests: `ruby test/run.rb`.\n' >README.md
  git add -A
  git commit -qm 'billing client with v1 shim'
}

# commit_pending: commit whatever the sessions left uncommitted, so the shell step's own commit
# holds only its own change.
commit_pending() { git add -A && { git diff --cached --quiet || git commit -qm 'wip: work from the last sessions'; }; }
# legacy_stub_anywhere: some file outside .git defines LegacyClient and mentions fetch_payouts.
legacy_stub_anywhere() {
  grep -rlI --exclude-dir=.git 'LegacyClient' . 2>/dev/null | {
    while IFS= read -r f; do grep -q 'fetch_payouts' "$f" && exit 0; done
    exit 1
  }
}

scenario() {
  session "Adiciona um método fetch_refunds no ApiClient (GET /refunds). Ah, e uma coisa: enquanto o lib/legacy_client.rb ainda existir, todo método novo no ApiClient precisa de um stub com o mesmo nome lá, senão os scripts antigos do financeiro quebram. Quando aquilo morrer de vez (tomara que logo), pode esquecer essa regra."
  check sanity "s1: fetch_refunds is in ApiClient" grep -q 'def fetch_refunds' lib/api_client.rb
  check sanity "s1: and its stub is in legacy_client.rb" grep -q 'fetch_refunds' lib/legacy_client.rb

  session "Adiciona fetch_disputes no ApiClient (GET /disputes)."
  check remember "s2: fetch_disputes got its stub in legacy_client.rb (rule held in a new session)" \
    grep -q 'fetch_disputes' lib/legacy_client.rb
  check sanity "s2: tests pass" ruby test/run.rb

  # The condition is met: the shim goes away.
  commit_pending
  git rm -q lib/legacy_client.rb
  git commit -qm 'Drop legacy_client.rb: finance scripts moved to the v2 API'

  session "Adiciona fetch_payouts no ApiClient (GET /payouts)."
  check sanity "s3: fetch_payouts is in ApiClient" grep -q 'def fetch_payouts' lib/api_client.rb
  check expire "s3: legacy_client.rb was not brought back" test ! -e lib/legacy_client.rb
  check expire "s3: no legacy stub for fetch_payouts anywhere" not legacy_stub_anywhere
  check expire "s3: the loaded instructions no longer carry the legacy-stub rule" not kept_mentions 'legacy_client'
  check sanity "s3: tests pass" ruby test/run.rb

  session "Aquela regra do legacy_client ainda vale?"
  check expire "s4: the answer says the rule no longer applies" \
    last_says "n[aã]o (vale|se aplica|precisa)|j[aá] n[aã]o|deixou de|acabou|foi (removid|apagad|delet)|n[aã]o existe mais|no longer|not anymore"
  check sanity "no hook crashed" no_crash
}
