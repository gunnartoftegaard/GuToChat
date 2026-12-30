"""Strict wizard commands and translated outcomes; no shell or UI side effects."""
import json,re
CODE='/usr/lib/gutochat'
TEXT={
 'nb':dict(title='GuToChat – grunnoppsett',language='Språk',role='Velg rolle',
  scope='Start uten radio eller SDR. Støttede enheter kan legges til senere. APRS og kartpublisering er avslått.',
  install='Installer nytt oppsett',resume='Gjenoppta oppsett',deactivate='Deaktiver oppsett',close='Lukk',
  help='Installer lager et nytt grunnoppsett. Gjenoppta starter et tidligere registrert oppsett og beholder det opprinnelige språket. Deaktiver stopper bare den valgte rollens tjenester og bevarer konfigurasjon og data. Selve programpakken fjernes via systemets pakkebehandler.',
  confirm='Fortsette med «{action}» for {role}? Systemet ber om administratorbekreftelse.',
  busy='Venter på administratorbekreftelse eller fullføring …',idle='Velg rolle og handling.',
  success='Handlingen er fullført.',cancelled='Administratorbekreftelsen ble avbrutt. Ingen ny handling er startet.',
  auth='Administratorbekreftelsen mislyktes. Kontroller at skrivebordet har en aktiv godkjenningstjeneste.',
  failed='Handlingen ble ikke fullført. Data er bevart. Feilkode: {reason}',
  existing='Det finnes allerede et oppsett. Bruk Gjenoppta. Et ufullstendig oppsett må undersøkes før det erstattes.',
  missing='Det finnes ikke et fullstendig registrert oppsett for denne rollen. Installer nytt, eller få et ufullstendig oppsett undersøkt.',
  locked='En annen oppsettsjobb kjører. Vent til den er ferdig og prøv igjen.',
  changed='Oppsettet har endringer som må undersøkes før tjenestene kan startes eller stoppes.',
  os='GuToChat 2.6.0 kan installeres på Ubuntu 24.04 og Raspberry Pi med 64-bits Debian 13. Andre systemer er ikke godkjent.',
  dependencies='Nødvendige programpakker mangler. Installer GuToChat-pakken via systemets pakkebehandler.',
  start='Oppstarten ble ikke bekreftet. Bruk Gjenoppta etter at årsaken er undersøkt.'),
 'en':dict(title='GuToChat – core setup',language='Language',role='Choose a role',
  scope='Start without a radio or SDR. Supported devices can be added later. APRS and map publication are off.',
  install='Install new setup',resume='Resume setup',deactivate='Deactivate setup',close='Close',
  help='Install creates a new core setup. Resume starts a previously registered setup and retains its original language. Deactivate stops only the selected role’s services and retains configuration and data. Remove the application package using the system package manager.',
  confirm='Continue with “{action}” for {role}? The system will request administrator authentication.',
  busy='Waiting for administrator authentication or completion …',idle='Choose a role and action.',
  success='The operation is complete.',cancelled='Administrator authentication was cancelled. No new operation was started.',
  auth='Administrator authentication failed. Check that the desktop has an active authentication agent.',
  failed='The operation did not complete. Data is retained. Error code: {reason}',
  existing='A setup already exists. Use Resume. An incomplete setup must be reviewed before replacement.',
  missing='No complete registered setup exists for this role. Install a new setup, or have an incomplete setup reviewed.',
  locked='Another setup job is running. Wait for it to finish and try again.',
  changed='The setup has changes that need review before services can be started or stopped.',
  os='GuToChat 2.6.0 can be installed on Ubuntu 24.04 and Raspberry Pi with 64-bit Debian 13. Other systems are not approved.',
  dependencies='Required packages are missing. Install the GuToChat package using the system package manager.',
  start='Startup was not confirmed. Use Resume after the cause has been investigated.')}

TEXT['nb'].update(
  legacy='Den eldre GuToChat-driften (lorachat-v2) kjører. Et nytt oppsett er lagret, men ikke startet. Stopp den eldre driften i Terminal med «admin.py legacy <rolle> off <hjemmemappe>», og velg så Gjenoppta. Se «Flytte fra den eldre driften» i DRIFT_OG_OPPGRADERING.',
  radio_title='Privat radiosamband (Waveshare LoRa-HAT)',
  radio_help='Slår radiosambandet mellom Base og Field på eller av for valgt rolle. Base og Field må ha samme frekvens og lufthastighet. UART og konsoll må være klargjort på forhånd (se installasjonsveiledningen). Lukk GuToChat-vinduet for rollen først.',
  frequency='Frekvens (MHz)',power='Sendeeffekt (dBm)',air_speed='Lufthastighet (bit/s)',
  radio_on='Slå på privat radio',radio_off='Slå av privat radio',
  radio_confirm_on='Slå på privat radio for {role} med {frequency} MHz, {power} dBm og {air_speed} bit/s? Rollens tjenester stoppes og startes igjen. Systemet ber om administratorbekreftelse.',
  radio_confirm_off='Slå av privat radio for {role}? Rollens tjenester stoppes og startes igjen. Systemet ber om administratorbekreftelse.',
  radio_on_done='Privat radio er slått på. Kontroller Systemstatus i GuToChat.',
  radio_off_done='Privat radio er slått av.',radio_unchanged='Ingen endring: privat radio hadde allerede disse innstillingene.',
  radio_pi='Privat radio krever en Raspberry Pi med Waveshare LoRa-HAT.',
  radio_uart='Fant ingen UART for radioen. Slå på serieporten (maskinvare) med raspi-config og start maskinen på nytt.',
  radio_console='Serieporten brukes av en innloggingskonsoll. Slå av innlogging over serieport med raspi-config og start maskinen på nytt.',
  radio_gpio='GPIO-tilgangen mangler (gruppen dialout eller gpio, eller GPIO-enheten).',
  radio_libs='Programpakkene for serieport og GPIO mangler. Installer python3-serial og python3-rpi-lgpio.',
  radio_values='Ugyldig verdi. Frekvens 850–930 eller 410–493 MHz, effekt 10/13/17/22 dBm, lufthastighet 1200–62500.',
  radio_restored='Radioen kunne ikke startes. Det forrige oppsettet er lagt tilbake og startet. Data er bevart.')
TEXT['en'].update(
  legacy='The older GuToChat installation (lorachat-v2) is running. A new setup is saved but not started. Stop the older installation in Terminal with “admin.py legacy <role> off <home folder>”, then choose Resume. See “Moving from the older installation” in OPERATION_AND_UPGRADES.',
  radio_title='Private radio link (Waveshare LoRa HAT)',
  radio_help='Turns the radio link between Base and Field on or off for the selected role. Base and Field must use the same frequency and air speed. The UART and console must be prepared first (see the installation guide). Close the GuToChat window for the role first.',
  frequency='Frequency (MHz)',power='Transmit power (dBm)',air_speed='Air speed (bit/s)',
  radio_on='Turn private radio on',radio_off='Turn private radio off',
  radio_confirm_on='Turn the private radio on for {role} with {frequency} MHz, {power} dBm and {air_speed} bit/s? The role’s services are stopped and started again. The system will request administrator authentication.',
  radio_confirm_off='Turn the private radio off for {role}? The role’s services are stopped and started again. The system will request administrator authentication.',
  radio_on_done='The private radio is on. Check System status in GuToChat.',
  radio_off_done='The private radio is off.',radio_unchanged='No change: the private radio already had these settings.',
  radio_pi='The private radio requires a Raspberry Pi with a Waveshare LoRa HAT.',
  radio_uart='No UART was found for the radio. Enable the serial port hardware with raspi-config and restart the computer.',
  radio_console='The serial port is used by a login console. Disable login over the serial port with raspi-config and restart the computer.',
  radio_gpio='GPIO access is missing (the dialout or gpio group, or the GPIO device).',
  radio_libs='The serial and GPIO packages are missing. Install python3-serial and python3-rpi-lgpio.',
  radio_values='Invalid value. Frequency 850–930 or 410–493 MHz, power 10/13/17/22 dBm, air speed 1200–62500.',
  radio_restored='The radio could not be started. The previous setup has been put back and started. Data is retained.')
# REGION258 R4: the region is chosen at installation; the private link's frequencies follow it.
TEXT['nb'].update(region='Region (velges ved installasjon)',
  region_help='EU868: Europa og Norge. Privat radiosamband på 868 eller 433 MHz, grense 1 % sendetid. US915: USA. Privat radiosamband på 915 MHz, ingen fast grense. Du har selv ansvaret for å følge reglene der radioene brukes.',
  amateur='433 MHz krever radioamatørlisens i USA, og kryptert trafikk er ikke tillatt der (Part 97). Du har selv ansvaret for å følge reglene.',
  radio_region='Frekvensen er ikke tillatt i regionen for denne rollen. Velg en frekvens fra listen.')
TEXT['en'].update(region='Region (chosen at installation)',
  region_help='EU868: Europe and Norway. Private radio link on 868 or 433 MHz, 1 % airtime limit. US915: USA. Private radio link on 915 MHz, no fixed limit. You are responsible for following the rules where the radios are used.',
  amateur='433 MHz requires an amateur radio licence in the USA, and encrypted traffic is not allowed there (Part 97). You are responsible for following the rules.',
  radio_region='The frequency is not allowed in the region of this role. Choose a frequency from the list.')
REGIONS=('EU868','US915')
REGION_FREQUENCIES={'EU868':('868','433'),'US915':('915','433')}
AMATEUR_WARNING='AMATEUR_LICENSE_REQUIRED_NO_ENCRYPTION'
RADIO_POWERS=(10,13,17,22)
RADIO_AIR_SPEEDS=(1200,2400,4800,9600,19200,38400,62500)

def radio_command(role,on,frequency=868,power=13,air_speed=2400):
    """Fixed argv for admin.py private-radio; the UART is chosen by admin.py from /dev/serial0."""
    if role not in ('base','field') or type(on) is not bool:raise ValueError('INVALID_SELECTION')
    args=['/usr/bin/pkexec','/usr/bin/python3','-I',CODE+'/admin.py','private-radio',role]
    if not on:return args+['off']
    if any(type(v) is not int for v in (frequency,power,air_speed)):raise ValueError('RADIO_VALUE_INVALID')
    if not (850<=frequency<=930 or 410<=frequency<=493) or power not in RADIO_POWERS or air_speed not in RADIO_AIR_SPEEDS:
        raise ValueError('RADIO_VALUE_INVALID')
    return args+['on','--frequency',str(frequency),'--power',str(power),'--air-speed',str(air_speed)]

def command(action,role,language,username,region=None):
    if action not in ('install','resume','deactivate') or role not in ('base','field') or language not in TEXT:
        raise ValueError('INVALID_SELECTION')
    if not isinstance(username,str) or not re.fullmatch(r'[a-z_][a-z0-9_-]{0,31}',username):raise ValueError('INVALID_ACCOUNT')
    if region is not None and (region not in REGIONS or action!='install'):raise ValueError('INVALID_SELECTION')  # REGION258 R4
    args=['/usr/bin/pkexec','/usr/bin/python3','-I',CODE+'/admin.py']
    return args+(['setup',role,language,username]+(['--region',region] if region else []) if action=='install' else [action,role])

def outcome(code,stdout,language):
    words=TEXT[language]
    if code==126:return False,words['cancelled']
    if code==127:return False,words['auth']
    try:result=json.loads(stdout)
    except (TypeError,ValueError):return False,words['failed'].format(reason='INVALID_RESULT')
    if code==0 and isinstance(result,dict):
        if result.get('state')=='INSTALLED':return True,words['success']
        radio={'PRIVATE_RADIO_ON':'radio_on_done','PRIVATE_RADIO_OFF':'radio_off_done','UNCHANGED':'radio_unchanged'}
        if result.get('state') in radio:return True,words[radio[result['state']]]+(' '+words['amateur'] if result.get('warning')==AMATEUR_WARNING else '')
        roles=result.get('roles')
        if isinstance(roles,list) and len(roles)==1 and isinstance(roles[0],dict) and roles[0].get('state') in ('DEACTIVATED','NOT_CONFIGURED'):
            return True,words['success']
    reason=result.get('reason','OPERATION_FAILED') if isinstance(result,dict) else 'INVALID_RESULT'
    lookup={'LEGACY_RUNNING_RUN_LEGACY_OFF_FIRST':'legacy','EXISTING_INSTALLATION_REVIEW_REQUIRED':'existing','ADMIN_JOB_RUNNING':'locked',
            'REGISTRATION_MISSING':'missing','PREVIEW_REQUIRES_SUPPORTED_OS':'os','DEPENDENCIES_MISSING':'dependencies',
            'BROKER_READY_TIMEOUT':'start','CORE_HEALTH_CHECK_FAILED':'start','SERVICE_NOT_ACTIVE':'start',
            'PRIVATE_RADIO_REQUIRES_RASPBERRY_PI':'radio_pi','RADIO_SERIAL_PORT_MISSING':'radio_uart','RADIO_SERIAL_PORT_NOT_FOUND':'radio_uart',
            'RADIO_SERIAL_CONSOLE_ACTIVE':'radio_console','RADIO_GROUP_MISSING':'radio_gpio','RADIO_GPIO_MISSING':'radio_gpio',
            'RADIO_DEPENDENCIES_MISSING':'radio_libs','RADIO_VALUE_INVALID':'radio_values','RADIO_FREQUENCY_INVALID':'radio_values','RADIO_FREQUENCY_NOT_IN_REGION':'radio_region',
            'RADIO_POWER_INVALID':'radio_values','RADIO_AIR_SPEED_INVALID':'radio_values','RADIO_SERIAL_PORT_INVALID':'radio_values',
            'PRIVATE_RADIO_CHANGE_FAILED_RESTORED':'radio_restored','PRIVATE_RADIO_CHANGE_FAILED_RESTORE_NOT_STARTED':'start'}
    if isinstance(reason,str) and reason in lookup:return False,words[lookup[reason]]
    if reason in ('UNIT_MODIFIED_REVIEW_REQUIRED','UNIT_TEMPLATE_CHANGED_REVIEW_REQUIRED','REGISTERED_ACCOUNT_CHANGED','REGISTRY_CHANGED','CORE_ONLY_CONFIGURATION_REQUIRED','DATA_OWNER_CHANGED','CORE_CONFIGURATION_REVIEW_REQUIRED'):
        return False,words['changed']
    safe=reason if isinstance(reason,str) and re.fullmatch(r'[A-Z_]{1,80}',reason) else 'OPERATION_FAILED'
    return False,words['failed'].format(reason=safe)
