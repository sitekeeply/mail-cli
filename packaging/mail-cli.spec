Name:           mail-cli
Version:        %{mail_version}
Release:        1
Summary:        Multi-account IMAP/SMTP command line client and MCP server
License:        LicenseRef-Unspecified
Source0:        mail-cli
Source1:        mail-cli-mcp
AutoReqProv:    no

# PyInstaller appends the runtime archive to the ELF. Never strip the executables.
%global __os_install_post %{nil}
%global debug_package %{nil}
%global _build_id_links none

%description
Standalone mail-cli and mail-cli-mcp with a bundled runtime.

%install
install -Dm755 %{SOURCE0} %{buildroot}/usr/bin/mail-cli
install -Dm755 %{SOURCE1} %{buildroot}/usr/bin/mail-cli-mcp

%files
/usr/bin/mail-cli
/usr/bin/mail-cli-mcp
