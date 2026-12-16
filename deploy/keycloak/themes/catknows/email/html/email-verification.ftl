<#import "template.ftl" as layout>
<@layout.emailLayout>
<h1 style="margin:0 0 12px 0;font-size:24px;line-height:1.25;font-weight:700;color:#F5F0EB;">One tap and you're in &#128572;</h1>
<p style="margin:0;color:#F5F0EB;">Confirm this is your email, then connect your Skool community and let your AI do the clicking.</p>
<@layout.action link=link label="Confirm my email" />
<p style="margin:0;font-size:13px;color:#9C9690;">The link works for ${linkExpirationFormatter(linkExpiration)}. Didn't sign up? Ignore this mail and nothing happens.</p>
</@layout.emailLayout>
