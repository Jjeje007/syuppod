# -*- coding: utf-8 -*-
# -*- python -*-
# Part of syuppo package
# Copyright © 2019-2021 Venturi Jérôme : jerome dot Venturi at gmail dot com
# Distributed under the terms of the GNU General Public License v3

import re
import argparse
import sys

## TODO TODO TODO for client part, what about not just checking if option are ok
#                 we should parse it, and return for exemple dict? 
# TODO  bash autocomplete
# TODO  make opt word not all required : like argparse default if --available you can write --a 
#       and it's match if there nothing eles which start by --a . Same here with for exemple:
#       --count : this can be both|session|overall -> for both you could write 'b' or 'bo' or 'bot' or ...

class CustomArgsCheck:
    """
    Advanced arguments checker which implant specific parsing
    """
    def __init__(self):
        # this is shared across method
        self.shared_date = r'(?:\:s|\:m|\:l|\:f)?'
    
    def _check_args_interval(self, interval):
        """
        Checking interval typo and converting to seconds
        """
        
        # By pass to implant ClientParserHandler args parse 
        if 'display' in interval:
            pattern = re.compile(r'^display(?:\:seconds)?$')
            if not pattern.match(interval):
                self.parser.error(f'\'{interval}\' is not an valid interval !')
            return interval
        
        pattern = re.compile(r'^(?:\d+(?:d|w|h){1})+$')
        if not pattern.match(interval):
            self.parser.error(f'\'{interval}\' is not an valid interval !')
        pattern = re.compile(r'(\d+)(\w{1})')
        converted = 0
        for match in pattern.finditer(interval):
            if match.group(2) == 'h':
                converted += int(match.group(1)) * 3600
            elif match.group(2) == 'd':
                converted += int(match.group(1)) * 86400
            elif match.group(2) == 'w':
                converted += int(match.group(1)) * 604800
            else:
                # This should'nt happend :)
                self.parser.error(f'Got invalid interval while parsing: \'{match.string}\', ', 
                                  f'regex \'{match.re}\'.')
        # Ok so converted should be greater or equal to 86400 (mini sync/git interval)
        if converted < 86400:
            self.parser.error(f'Interval \'{interval}\' too small: minimum is 24 hours / 1 day !')
        return converted
    
    def _check_args_portage_count(self, count):
        """Checking portage count argument"""
        pattern = re.compile(r'^both$|^session$|^overall$')
        if not pattern.match(count):
            self.parser.error(f'invalid choice: \'{count}\' (choose from \'both\', \'session\' or \'overall\').')
        return count
    
    def _check_args_portage_timestamp(self, timestamp):
        """Checking portage timestamp argument"""
        pattern = re.compile(r'^date{0}$|^elapsed$|^unix$'.format(self.shared_date))
        if not pattern.match(timestamp):
            self.parser.error(f'invalid choice: \'{timestamp}\' (choose from \'date\', \'elapsed\' or \'unix\').')
        return timestamp
    
    def _check_args_portage_elapse_remain(self, opt):
        """Checking portage elapsed or remain argument"""
        pattern = re.compile(r'^seconds$|^human$')
        if not pattern.match(opt):
            self.parser.error(f'invalid choice: \'{opt}\' (choose from \'seconds\' or \'human\').')
        return opt
    
    def _check_args_portage_available(self, available):
        """Checking portage available argument"""
        pattern = re.compile(r'^full$|^version$|^minimal$')
        if not pattern.match(available):
            self.parser.error(f'invalid choice: \'{available}\' (choose from \'full\', \'version\' or' 
                                                                 f' \'minimal\').')
        return available
    
    def _check_args_portage_last(self, last):
        """Checking portage last argument"""
        pattern = re.compile(r'^state$|^failed$|^total$|'
                             r'^start{0}$|^stop{0}$|'.format(self.shared_date)
                             + r'^elapsed$|^duration$')
        if not pattern.match(last):
            self.parser.error(f'invalid choice: \'{last}\' (choose from \'state\', \'start\', \'stop\', \'total\' '
                                                          f'\'failed\', \'elapsed\' or \'duration\').')
        return last

    #def _check_args_advanced_debug(self, adv):
        #"""Checking advanced debug arguments"""
        #if 'logparser' in adv:
            #return { 'logparser' : True }
        #else:
            #self.parser.error(f"invalid choice: '{adv}' (valid choices:"
                              #+ " 'logparser').")
                              
class DictAction(argparse.Action):
    """Advanced Action which add each choices value to dictionnary
    as key and with default value to False. Then modify 
    default key value False to True if key is present in called values.
    For exemple: 
        choices = [ 'item1', 'item2' ]
        then default dict = { 'item1' : False, 'item2' : False }
        If called with 'item1' then:
        returned dict = { 'item1' : True, 'item2' : False }
    It's easy to add more key: just add more choices :)   
       Inspirated by https://stackoverflow.com/a/22636121 thx!!"""
    
    def __init__(self, **kwargs):
        """Adding default values"""
        super().__init__(**kwargs)
        ## Make sure we have choices
        if self.choices:
            self.default = { item : False for item in self.choices }
        else:
            raise ValueError('choices is required to use this action')
    
    def __call__(self, parser, namespace, values, option_string=None):
        """Modify default values"""
        for item in values:
            self.default[item] = True
        setattr(namespace, self.dest, self.default)


class DaemonParserHandler(CustomArgsCheck):
    """
    Handle daemon arguments parsing
    """
    def __init__(self, pathdir, version):
        prog = 'syuppod'
        self.pathdir = pathdir
        self.parser = argparse.ArgumentParser(prog=prog,
                                              description='Daemon which auto update portage tree' 
                                              ' and pretend world update for gentoo portage package manager.', 
                                              epilog='By default, %(prog)s will start in log level \'info\'.' 
                                              ' Interactive mode: log to terminal. Init mode: log to system' 
                                              ' log, debug to \'{0}\''.format(self.pathdir['debuglog']) 
                                              + ' and stderr to \'{0}\'.'.format(self.pathdir['fdlog']))
        # Optionnal arguments 
        # Changing title to reflect other title 
        # thx --> https://stackoverflow.com/a/16981688/11869956
        self.parser._optionals.title = '<optional arguments>'
        self.parser.add_argument('-v', 
                            '--version', 
                            action = 'version', 
                            version = '%(prog)s: version ' + version 
                            + ' - Copyright (C) 2019-2020 Jérôme Venturi,' 
                            ' <jerome dot venturi at gmail dot com> - License: GNU/GPL V3.')
        # Logging Options
        log_arg = self.parser.add_argument_group('<log options>')
        log_arg.add_argument('-d', 
                        '--debug', 
                        help = f'start daemon in log level \'debugg\'.', 
                        action = 'store_true')
        log_arg.add_argument('-q', 
                        '--quiet', 
                        help = 'start daemon in log level \'quiet\'.', 
                        action = 'store_true')
        # Portage Options
        portage_arg = self.parser.add_argument_group('<portage options>')
        portage_arg.add_argument('-s',
                            '--sync',
                            help = 'sync interval for portage update tree. Where \'int\' should be this form: 1w = 1 week, 1d = 1 day and 1h = 1 hour. Can be add together, for exemple: 1d12h, 1w12h, 1w2d1h... Minimum and default is 1d (1 day).', 
                            metavar = 'int',
                            type=self._check_args_interval,
                            default = 86400)
        advanced_debug = self.parser.add_argument_group('<advanced debug options>')
        advanced_debug.add_argument('--nodbus',
                                    help = """Disable dbus binding""",
                                    action = 'store_true')
        advanced_debug.add_argument('--dryrun',
                                    help = """Run daemon without writing/creating anything to statefile or logs.
                                            This intend to be run from terminal.""",
                                    action = 'store_true')
        advanced_debug.add_argument('--vdebug',
                                    help = """Enable advanced debug for [m]odules:
                                            logparser, logparserlines (logparser plus every
                                            emerge.log line it reads), durations (every
                                            build recorded in the durations database),
                                            procrunning (every process looked at when
                                            searching for a world, system, sync or
                                            portage emerge).
                                            Needs --debug. Be carrefull this make
                                            ALOT of log.""",
                                    metavar = 'm',
                                    action = DictAction,
                                    nargs = '+',
                                    choices = [ 'logparser', 'logparserlines',
                                                'durations',
                                                'procrunning' ])
    def parsing(self):
        self.args = self.parser.parse_args()
        return self.args

# TODO : Interactive shell  : https://code-maven.com/interactive-shell-with-cmd-in-python

class ClientParserHandler(CustomArgsCheck):
    """Handle client arguments parsing"""
    def __init__(self, version):
        # Init super class
        super().__init__()
        prog = 'syuppoc'
        self.parser = argparse.ArgumentParser(prog=prog,
                                              description='Dbus client for syuppod daemon. Control and '
                                              ' retrieve informations from an already running daemon.')
        ## Global options
        self.parser.add_argument('-v', 
                                '--version', 
                                action = 'version', 
                                version = '%(prog)s: version ' + version + 
                                ' - Copyright (C) 2019-2020 Jérôme Venturi,' 
                                ' <jerome dot venturi at gmail dot com> - License: GNU/GPL V3.')
        self.parser.add_argument('-m',
                                 '--machine',
                                 action = 'store_true',
                                 help = 'display output to machine language.')
        self.parser._optionals.title = '<optional arguments>'
        portage_args   = self.parser.add_argument_group('<portage options>')
        portage_args.add_argument('--state',
                                  action = 'store_true',
                                  help = 'Display state of the last update tree.')
        portage_args.add_argument('--status',
                                  action = 'store_true',
                                  help = 'Display current status from the updater tree.')
        portage_args.add_argument('--error',
                                  action = 'store_true',
                                  help = 'Display current error count.')
        portage_args.add_argument('--count',
                                  metavar = 'cnt',
                                  nargs = '?',
                                  const = 'both',
                                  choices = [ 'session', 'overall', 'both' ],
                                  #type = self._check_args_portage_count,
                                  help = 'Display successfully update count. Where \'cnt\' should be one of: ' 
                                  '\'session\', \'overall\' or \'both\'. \'session\' is count from current '
                                  'session and \'overall\' from the first run ever. Default is \'both\' with in '
                                  'order: \'overall\', \'session\').')                                  
        portage_args.add_argument('--available',
                                  metavar = 'avl',
                                  nargs = '?',
                                  const = 'minimal',
                                  type = self._check_args_portage_available,
                                  help = 'Display available portage\'s package update. Where \'avl\' could be '
                                  'one of: \'full\', \'version\' or \'minimal\'. \'full\' will display '
                                  'available or not available follow by installed package version and  ' 
                                  'available package version (if any). \'version\' will display package '
                                  'version if available (otherwise: nothing). \'minimal\' will display just'
                                  ' available or not available.')
        portage_args.add_argument('--timestamp',
                                  metavar = 'tsp',
                                  nargs = '?',
                                  const = 'date:m',
                                  type = self._check_args_portage_timestamp,
                                  help = "Date of the last synchronization: 'date[:format]' (default), 'elapsed' "
                                  "or 'unix'. Date formats: s(hort), m(edium, default), l(ong), f(ull).")
        portage_args.add_argument('--interval',
                                  metavar = 'int',
                                  nargs = '?',
                                  const = 'display',
                                  type = self._check_args_interval,
                                  help = "Interval between two synchronizations: 'display' (default) or "
                                  "'display:seconds'.")
        portage_args.add_argument('--elapsed',
                                  metavar = 'ela',
                                  nargs = '?',
                                  const = 'human',
                                  type = self._check_args_portage_elapse_remain,
                                  help = "Time since the last synchronization: 'human' (default) or 'seconds'.")
        portage_args.add_argument('--remain',
                                  metavar = 'rmn',
                                  nargs = '?',
                                  const = 'human',
                                  type = self._check_args_portage_elapse_remain,
                                  help = "Time left before the next synchronization: 'human' (default) or "
                                  "'seconds'.")
        portage_args.add_argument('--packages',
                                  action = 'store_true',
                                  help = 'Display packages\'s update related informations from `emerge --pretend`.'
                                  ' This will NOT run an `emerge --pretend` in a background.')
        portage_args.add_argument('--estimate',
                                  metavar = 'est',
                                  nargs = '?',
                                  const = 'human',
                                  type = self._check_args_portage_elapse_remain,
                                  help = 'Estimated build time of the available updates, from the past builds '
                                  "of each package: 'human' (default) or 'seconds'. Packages never built "
                                  'before are counted apart.')
        portage_args.add_argument('--current',
                                  action = 'store_true',
                                  help = 'Display the package being built by the emerge running right now, and'
                                  ' its phase. Any emerge is followed, not only a world update. When several'
                                  ' emerge run at once, only their number is displayed.')
        portage_args.add_argument('--progress',
                                  metavar = 'prg',
                                  nargs = '?',
                                  const = 'human',
                                  type = self._check_args_portage_elapse_remain,
                                  help = 'Progress of the running emerge: packages done, total and time left, '
                                  "the latter as 'human' (default) or 'seconds'.")
        portage_args.add_argument('--last',
                                  metavar = 'lst',
                                  nargs = '?',
                                  const = 'elapsed',
                                  type = self._check_args_portage_last,
                                  help = "Last world update: 'elapsed' (default), 'duration', 'start[:format]', "
                                  "'stop[:format]', 'state', 'total' or 'failed'. Date formats: see "
                                  "--timestamp. States: 'complete', 'incomplete' (stopped half way), "
                                  "'partial' (went on without the packages that failed).")
        portage_args.add_argument('--forced',
                                  action = 'store_true',
                                  help = 'Force recalculation of the packages informations. This will send forced command' 
                                  ' to daemon. Normally, this is done automatically when syuppod sync or when world update' 
                                  ' have been run.')
        portage_args.add_argument('--all',
                                  action = 'store_true',
                                  help='Display all the informations in one time with defaults options.')
        
    def parsing(self):
        args = self.parser.parse_args()
        # Print usage if no arg has been given
        noarg = True
        for arg in vars(args):
            if getattr(args, arg):
                noarg = False
                break
        if noarg:
            self.parser.print_usage(file=sys.stderr)
            self.parser.exit(status=1)
        # everything is ok ;)
        return args

