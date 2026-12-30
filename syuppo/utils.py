# -*- coding: utf-8 -*-
# -*- python -*- 
# Part of syuppo package
# Copyright © 2019-2021 Venturi Jérôme : jerome dot Venturi at gmail dot com
# Distributed under the terms of the GNU General Public License v3

import os
import pathlib
import re
import errno
import sys
import time
import signal
import gettext
import logging
import pwd

from collections import deque
from syuppo._distutils_compat import StrictVersion, _strtobool
from ctypes import cdll

try:
    from babel.dates import format_datetime
    from babel.dates import LOCALTZ
except Exception as exc:
    print(f'Error: unexpected while loading babel modules: {exc}', 
                                                  file=sys.stderr)
    print('Error: exiting with status \'1\'.', file=sys.stderr)
    sys.exit(1)

_ = gettext.gettext


class StateInfo:
    """
    Write, edit or get info to and from state file
    """
    
    def __init__(self, **kwargs):
        self.logger_name = f'::{__name__}::StateInfo::'
        logger = logging.getLogger(f'{self.logger_name}init::')        
        self.pathdir = kwargs['pathdir']
        # Load factory opts
        self.stateopts = kwargs['stateopts']
        # For dry run
        self.dryrun = kwargs.get('dryrun', False)
        # Re(s) for search over option
        # so normal_opt match everything except line starting with '#'
        self.normal_opt = re.compile(r'^(?!#)(.*):\s(.*)$')
        self.hashtag_opt = re.compile(r'^(#.*)$')
        # TEST try to wait before exiting if SIGTERM is receive 
        # and if we are processing something to 'save' (ie write to statefile)
        # This is not as bad as we think if program exit when we are writing something:
        # We will only lost theses write but any way this class can rewrite / extract good
        # opts and remove wrong ones (but we don't know if it could recover from a corrupt file ...)
        self.saving = False
        # Detected newfile
        # True if newfile have been create so default opts have been 
        # written, then don't need to load with calling self.load() just load 
        # from stateopts directly
        self.newfile = False
        # Create / check statefile opts
        if self.dryrun:
            logger.debug('Dryrun is enable, skip checking/creating statefile.')
            return
        self.__check_config()
    
    
    def save(self, *args):
        """
        save specific(s) information(s) to already create statefile
        """
        
        logger = logging.getLogger(f'{self.logger_name}save::') 
        
        if self.dryrun:
            call = 'None ?!'
            if args:
                call = args
            logger.debug('Dryrun is enable, skipping save for:'
                         + f' {call}')
            return
        
        # This will protect all the process even we could write nothing
        self.saving = True
        logger.debug('Setting saving flag to True.')
        with self.__open('r+') as mystatefile:
            statefile = mystatefile.readlines()   # Pull the file contents to a list
            changed = False
            for item in args:
                option = str(item[0])
                value = str(item[1])
                found = False
                skip = False
                for index, line in enumerate(statefile):
                    if re.match(r'^' + option + r':.*$', line):
                        # make sure save request option != current line option
                        current_value = re.match(r'^' + option + r':\s*(.*)$', line).group(1)
                        if current_value == value:
                            logger.debug(f'Reject requested operation on save for option' 
                                              + f' \'{option}\', using value: \'{value}\':'
                                              + f' loaded value is equal ({current_value}).')
                            # Any way we found it, but we skip
                            found = True
                            skip = True
                            break
                        logger.debug(f'\'{option}: {value}\'.')
                        # Change line 
                        statefile[index] = f'{option}: {value}\n'
                        found = True
                        changed = True
                        break
                    # We have a problem !
                if not found and not skip:
                    logger.debug(f'Match failed for option: {option}: {value} !')
                    logger.error(f'Failed to write \'{option}: {value}\''
                                        + ' to statefile: {0}'.format(self.pathdir['statelog'])
                                        + ' (please report this !)')
            # So now erase / rewrite only if something change
            # but it should !!
            if changed:
                #So we are writing to statefile
                #self.saving = True
                # Erase the file
                mystatefile.seek(0)
                mystatefile.truncate()
                    
                for line in statefile:
                    mystatefile.write(line)
                # End write
                #self.saving = False
            else:
                logger.debug('Hum... Nothing to write... Ciao...')
        self.saving = False
        logger.debug('Resetting saving flag to False.') 
                

    def load(self, *args):
        """
        Read all opts line (line starting with '#' is ignored)
        and return as dict with key: option and value: value from line 'option: value'.
        Return all if no args or only specific from args.
        Args should be valid option(s) or it will be rejected.
        """
        
        logger = logging.getLogger(f'{self.logger_name}load::')
        
        if self.dryrun:
            call = '(None) = loading all'
            if args:
                call = args
            logger.warning(f'Module: {__name__}, Class: StateInfo, Method: load(),' 
                           + ' dryrun is enable but received call for: {call}' 
                           + ' (please report this).')
            return
        
        logger.debug('Extracting options from statefile: {0}'.format(self.pathdir['statelog']))
        
        with self.__open('r') as mystatefile:
            statefile = [ line.rstrip('\n') for line in mystatefile ]
        # Ok so we load all strip line from statefile at once
        # Any way, construct all the dict, then return all if no args, or only specified by args
        stateopts_load = { }
        for line in statefile:
            key = False
            value = False
            if self.normal_opt.match(line):
                key = self.normal_opt.match(line).group(1)
                # So try to convert value
                value = self.normal_opt.match(line).group(2)
                value = self.__convert(value)
                logger.debug(f'Add key: \'{key}\' and value: \'{value}\' to load list.')
                stateopts_load[key] = value
            else:
                logger.debug(f'Reject line: \'{line}\'.')
        # Ok so now we have construct dict then return all if full=True or key specified by to_load
        if not stateopts_load:
            logger.debug('Failed to parse options: nothing have been add to load list...')
            logger.error('Failed to parse options for statefile:' 
                              + ' {0}'.format(self.pathdir['statelog']))
            # So load default values from self.stateopts
            for key, value in self.stateopts.items():
                if not re.match(r'^#.*$', key):
                    # Don't need to convert because self.stateopts have already good type
                    logger.debug(f'Add default key: \'{key}\' and default' 
                                      + f' value: \'{value}\' to load list.')
                    stateopts_load[key] = value
            logger.error('Loaded default options for statefile (please report this).')
        
        if not args:
            logger.debug('Returning all load list.')
            return stateopts_load
        
        partial_stateopts_load = { }
        for item in args:
            try:
                partial_stateopts_load[item] = stateopts_load[item]
            except KeyError as error:
                logger.debug(f'Reject wrong load request: \'{item}\'')
                continue
            else:
                logger.debug(f'Returning requested \'{item}\':' 
                                  + f' \'{stateopts_load[item]}\'.')
        return partial_stateopts_load if partial_stateopts_load else False
        

    def __open(self, request_mode):
        """
        Open specific statefile, this intend to be used as context manager.
        """
        logger = logging.getLogger(f'{self.logger_name}__open::') 
        msg = 'writing' if request_mode == 'r+' else 'reading'
        #msg = 'reading'
        #if request_mode == 'r+':
            #msg = 'writing'
            #self.saving = True
            #logger.debug('Setting saving flag to True')
        try:
            if pathlib.Path(self.pathdir['statelog']).is_file():
                logger.debug(f"Opening \'{self.pathdir['statelog']}\' for {msg}.")
                return pathlib.Path(self.pathdir['statelog']).open(mode=request_mode)
            else:
                msg = 'creating'
                #self.saving = True
                #logger.debug('Setting saving flag to True')
                logger.debug(f"Creating state file: {self.pathdir['statelog']}")
                return pathlib.Path(self.pathdir['statelog']).open(mode='w')
        except (OSError, IOError) as error:
            logger.critical(f"While {msg} \'{self.pathdir['statelog']}\'" 
                            + f' state file: {error}.')
            logger.critical('Exiting with status \'1\'.')
            sys.exit(1)
        #finally:
            #Reset saving to False
            #self.saving = False
            #logger.debug('Resetting saving flag to False')
    
    
    def __convert(self, opt):
        """
        Try to convert opt from str() to int() or bool()
        if failed return original opt (so str()), StrictVersion need str()
        """
        logger = logging.getLogger(f'{self.logger_name}__convert::') 
        from_type = type(opt)
        converters = {
            'int'   :   int,
            'bool'  :   [ bool, _strtobool ]
            }
        for key, convert in converters.items():
            try:
                if key == 'bool':
                    opt = convert[0](convert[1](opt))
                else:
                    opt = convert(opt)
            except ValueError as error:
                logger.debug(f'Reject \'{opt}\' mismatch filter {key}(): {error}')
                continue
            else:
                logger.debug(f'Convert \'{opt}\' from {from_type}() to {key}().')
                break
        return opt
    
    
    def __compare(self, *opts, **kwargs):
        """
        compare vars using type int() or type StrictVersion() and return greatest if possible
        """
        logger = logging.getLogger(f'{self.logger_name}__compare::') 
        
        option = kwargs.get('option', '')
        # remove duplicate
        list(set(opts))
        logger.debug(f'List for option \'{option}\':'
                          + ' \'{0}\'.'.format(', '.join(str(x) for x in opts)))
        # Do we need to compare ?
        if len(opts) == 1:
            # we don't really know what we return: mean it could type != StrictVersion()/int()
            return opts[0]
        # Ok then compare
        ref_type = {
            'int'           :   int,
            'StrictVersion' :   StrictVersion
            }
        validate = [ ]
        greatest = False
        for key, comparator in ref_type.items():
            for value in opts:
                try:
                    # fixbug: AttributeError: 'StrictVersion' object has no attribute 'version'
                    # convert to str() because 'False' will match with filter StrictVersion (?!?) 
                    # then throw AttributeError at the second loop (validate)...
                    comparator(str(value))
                except ValueError as error:
                    logger.debug(f'Reject \'{value}\' mismatch filter {key}(): {error}')
                    continue
                else:
                    validate.append(value)
            if validate:
                greatest = validate[0]
                for value in validate:
                    # OK try to fix same bug ...
                    try:
                        if comparator(value) > comparator(greatest):
                            greatest = value
                    except AttributeError as error:
                        logger.debug(f'Reject \'{value}\' mismatch filter {key}(): {error}')
                        greatest = False
                        break
            if greatest:
                break
        return greatest
                
                
    def __check_config(self):
        """
        Check state file and its options, eventually create and add default options.
        So make statefile ready to load from and save to.
        """
        
        logger = logging.getLogger(f'{self.logger_name}__check_config::') 
        
        self.saving = True
        logger.debug('Setting saving flag to True.')
        with self.__open('r+') as mystatefile:
            if mystatefile.mode == 'w':
                self.newfile = True
                # Same here we are writig to statefile
                #self.saving = True
                for option, value in self.stateopts.items():
                    value = f': {value}' if not value == '' else ''
                    logger.debug(f'Adding default option: \'{option}{value}\'')
                    mystatefile.write(f'{option}{value}\n')
                # End writing
                #self.saving = False
            else:
                logger.debug('Inspecting state file: {0}'.format(self.pathdir['statelog']))
                
                # Ok so we have to reconstruct statefile list 
                # and remove all bad, wrong option 
                # move to right place good one (first pass)
                # Second pass, add missing option (at the end)
                # Third pass : merge duplicate / select greatest if possible
                # extract key (option) / value form dict and make lists to access from index
                default_option = list(self.stateopts)
                default_value = list(self.stateopts.values())
                changed = False
                statefile = [ ]
                tomerge = { }
                nline = 1
                index = 0
                # First pass
                for line in mystatefile:
                    # Remove '\n'
                    line = line.rstrip('\n')
                    found = False
                    ref = False
                    option = False
                    value = False
                    ## For bad option
                    # And also extract option / value from current line
                    if self.hashtag_opt.match(line):
                        ref = 'hashtag_opt'
                        option = self.hashtag_opt.match(line).group(1)
                        value = ''
                    elif self.normal_opt.match(line):
                        ref = 'normal_opt'
                        option = self.normal_opt.match(line).group(1)
                        value = self.normal_opt.match(line).group(2)
                    else:
                        changed = True
                        if len(self.stateopts) < index+1:
                            logger.debug(f'Reject out of range line {nline}, mismatch any filters: \'{line}\'.')
                            nline += 1
                            continue
                        else:
                            logger.debug(f'Reject line {nline}, mismatch any filters: \'{line}\'.')
                            # Then add default option
                            statefile.append([ default_option[index], default_value[index] ])
                            msg = ''
                            if not default_value[index] == '':
                                msg = f': {default_value[index]}'
                            logger.debug(f'Adding default option to line {nline}:'
                                            + ' \'{0}{1}\'.'.format(default_option[index], msg))
                            nline += 1
                            index += 1
                            continue
                    # line match regular expressions
                    ## For wrong option
                    if not option in self.stateopts:
                        changed = True
                        if len(self.stateopts) < index+1:
                            logger.debug(f'Reject out of range line {nline},' 
                                              + f' wrong or obsolete option: \'{line}\'.')
                            nline += 1
                            continue
                        else:
                            logger.debug(f'Reject line {nline}, wrong or obsolete option: \'{line}\'.')
                            # Then add default option
                            statefile.append([ default_option[index], default_value[index] ])
                            msg = ''
                            if not default_value[index] == '':
                                msg = f': {default_value[index]}'
                            # index+1 over nline
                            logger.debug('Adding default option to line {0}:'.format(index+1)
                                            + ' \'{0}{1}\'.'.format(default_option[index], msg))
                            nline += 1
                            index += 1
                            continue
                    ## Now at this point: line is validate, it's a valid option
                    ## For right place option
                    # First: if index is out of range then add to tomerge list (only if not hashtag)
                    if len(self.stateopts) < index+1:
                        logger.debug(f'Found out of range option at line {nline}: \'{line}\'.')
                        changed = True
                        # append tomerge list only normal_opt
                        if ref == 'hashtag_opt':
                            logger.debug(f'Unselect line {nline}, hashtag option merging is useless: \'{line}\'.')
                            continue
                        # the key will be the option and list will be value
                        if not option in tomerge:
                            tomerge[option] = [ ]
                        tomerge[option].append(value)
                        continue
                        # Nothing to had because self.stateopts is IndexError (out of range)
                    # Second check if it's in good place
                    if not default_option[index] == option:
                        logger.debug(f'Found unexcepted option at line {nline}: \'{line}\'.')
                        changed = True
                        # append tomerge list only normal_opt
                        if ref == 'hashtag_opt':
                            logger.debug(f'Unselect line {nline}, hashtag option merging is useless: \'{line}\'.')
                            continue
                        # the key will be the option and list will be value
                        if not option in tomerge:
                            tomerge[option] = [ ]
                        tomerge[option].append(value)
                        # Then add default option
                        statefile.append([ default_option[index], default_value[index] ])
                        msg = ''
                        if not default_value[index] == '':
                            msg = f': {default_value[index]}'
                        logger.debug('Adding default option to line {0}:'.format(index+1)
                                        + ' \'{0}{1}\'.'.format(default_option[index], msg))
                        # We add something so increment vars
                        index += 1
                        nline += 1
                        # Then jump to the next item
                        continue
                    ## All are validate
                    # Write to statefile list of list the validate line
                    logger.debug(f'Option Validate on line {nline}: \'{line}\'')
                    statefile.append([option, value ])
                    # increment vars
                    index += 1
                    nline += 1
               
                # Second pass: check missing option (at the end)
                nline = index + 1
                if len(statefile) < len(self.stateopts):
                    changed = True
                    for index in range(index, len(self.stateopts)):
                        statefile.append([ default_option[index], default_value[index] ])
                        msg = ''
                        if not default_value[index] == '':
                            msg = f': {default_value[index]}'
                        logger.debug(f'Adding default option to line {nline}:'
                                          + ' \'{0}{1}\'.'.format(default_option[index], msg))
                        nline += 1
                
                # Third pass: duplicate value / default value to greater
                # So here there is only normal_opt which will be merged
                if tomerge:
                    for item in statefile:
                        # If duplicate exits
                        if item[0] in tomerge:
                            # Try to compare using int() then StrictVersion()
                            greatest = self.__compare(*tomerge[item[0]], item[1], option=item[0])
                            #logger.name = f'{self.logger_name}config::'
                            if greatest:        
                                logger.debug(f'Merging value for option \'{item[0]}\':'
                                                    + f' current: \'{item[1]}\', newer: \'{greatest}\'.')
                                item[1] = greatest
                                continue
                            logger.debug('All filters failed, data cannot be' 
                                            + f' compared/merged for option \'{item[0]}\':'
                                            + ' \'{0}\'.'.format('|'.join(tomerge[item[0]])))
                            # First test if current value != default_value then keep it
                            # make self.stateopts str() because extracted value is/are str()
                            if not item[1] == str(self.stateopts[item[0]]):
                                logger.debug(f'Keeping value \'{item[1]}\'' 
                                                + f' (over: default_value=\'{self.stateopts[item[0]]}\' and' 
                                                + ' list=\'{0}\')'.format('|'.join(tomerge[item[0]]))
                                                + f' for option: \'{item[0]}\'.')
                            else:
                                # Pick the first value in the list 
                                # which is != default_value
                                found = False
                                for value in tomerge[item[0]]:
                                    # same here: make str() 
                                    if not value == str(self.stateopts[item[0]]):
                                        logger.debug(f'Selecting arbitrarily: \'{value}\'' 
                                                + f' (over: default_value=\'{self.stateopts[item[0]]}\' and' 
                                                + ' list=\'{0}\')'.format('|'.join(tomerge[item[0]]))
                                                + f' for option: \'{item[0]}\'.')
                                        item[1] = value
                                        found = True
                                        break
                                if not found:
                                    # Ok so take default_value...
                                    logger.debug(f'Selecting default value: \'{self.stateopts[item[0]]}\'' 
                                                    + f' (over: current=\'{item[1]}\' and' 
                                                    + ' list=\'{0}\')'.format('|'.join(tomerge[item[0]]))
                                                    + f' for option: \'{item[0]}\'.')
                                    item[1] = self.stateopts[item[0]]
                # End piouff ;p
                if changed:
                    # Erase file
                    mystatefile.seek(0)
                    mystatefile.truncate()
                    for option in statefile:
                        # Work around for hashtag
                        value = f': {option[1]}' if not option[1] == '' else ''
                        line = f'{option[0]}{value}\n'
                        mystatefile.write(line)
                    # End writing
                    logger.debug('Write changes to statefile: Success.')
                else:
                    logger.debug('All good, keeping previously state file untouched.')
        self.saving = False
        logger.debug('Resetting saving flag to False.')



# Durations: size in seconds, singular, plural
_UNITS = (
    (604800, 'week', 'weeks'),
    (86400, 'day', 'days'),
    (3600, 'hour', 'hours'),
    (60, 'minute', 'minutes'),
    )
# Rounding step, and the duration from which the next step takes over
_STEPS = {
    # One unit. Weeks only from two on: '10 days' says more than '1 week'.
    1   :   ((60, 3600), (3600, 86400), (86400, 14 * 86400), (604800, None)),
    # Two units: the step is the smaller one
    2   :   ((60, 86400), (3600, 604800), (86400, None)),
    }


def format_duration(seconds, units=2, translate=False):
    """
    Convert seconds to a readable duration, without seconds, rounded once

    units=2 for how long something takes or is left: '5 days and 10 hours'.
    units=1 for how long ago something happened, where a rough idea is
    enough: '5 days'.
    """
    tr = _ if translate else str
    seconds = int(seconds)
    if seconds < 0:
        return tr('any time now')
    if seconds == 0:
        return tr('now')
    if seconds < 60:
        return tr('less than a minute')

    for step, limit in _STEPS[units]:
        rounded = (seconds + step // 2) // step * step
        if limit is None or rounded < limit:
            break

    parts = []
    for size, one, many in _UNITS:
        if units == 1 and size != step:
            continue
        value, rounded = divmod(rounded, size)
        if value:
            parts.append('{0} {1}'.format(value, tr(one if value == 1 else many)))
    return (tr(' and') + ' ').join(parts)



class CatchExitSignal:
    """
    Catch SIGINT or SIGTERM signal and advise signal receive
    """
    # TODO Get sigkill !
    def __init__(self):
        self.logger_name = f'::{__name__}::CatchExitSignal::'
        logger = logging.getLogger(f'{self.logger_name}init::')
        self.exit = False
        logger.debug('Watching signal SIGINT.')
        signal.signal(signal.SIGINT, self.exit_gracefully)
        logger.debug('Watching signal SIGTERM.')
        signal.signal(signal.SIGTERM, self.exit_gracefully)

    def exit_gracefully(self, signum, frame):
        logger = logging.getLogger(f'{self.logger_name}exit_gracefully::')
        logger.debug(f'Got signal: \'{signum}\' on stack frame: \'{frame}\'.')
        logger.info(f'Received signal \'{signum}\'...')
        self.exit = True


class CheckProcRunning:
    """
    Check if specific process is running using /proc
    Adapt from https://stackoverflow.com/a/31997847/11869956
    """
    
    def __init__(self, advanced_debug=False):
        if not hasattr(logging, 'DEBUG2'):
            raise AttributeError("logging.DEBUG2 NOT setup.")
        
        # Setup logging
        self.logger_name = f'::{__name__}::CheckProcRunning::'
        logger = logging.getLogger(f'{self.logger_name}__init__::')
        self.advanced_debug = advanced_debug
        if self.advanced_debug:
            logger.setLevel(logging.DEBUG2)
        
        # WARNING: @./kernel/pid.c: #define RESERVED_PIDS           300
        # so we don't care before 300 atm (2020-12-13)
        self.pids_only = re.compile(r'^[3-9][0-9][0-9]$|^\d{4,}$')
        self.world = re.compile(r'^.*emerge.*\s(?:world|@world)\s*.*$')
        self.pretend = re.compile(r'.*emerge.*\s-\w*p\w*\s.*|.*emerge.*\s--pretend\s.*')
        self.sync = re.compile(r'.*emerge\s--sync\s*$')
        self.wrsync = re.compile(r'.*emerge-webrsync\s*.*$')
        self.system = re.compile(r'.*emerge.*\s(?:system|@system)\s*.*$')
        self.portage = re.compile(r""".*emerge.*\s(?:portage|sys-apps/portage|
                              =sys-apps/portage-(?:[\d+\.\-r]))\s*.*$""", re.X)
    
        logger.debug(f"Running with advanced_debug={advanced_debug}.")
        logger.debug2(f"Re pids_only: {self.pids_only}")
        logger.debug2(f"Re world_proc: {self.world}")
        logger.debug2(f"Re pretend_opt: {self.pretend}")
        logger.debug2(f"Re sync_proc: {self.sync},"
                      + f" wrsync_proc: {self.wrsync}")
        logger.debug2(f"Re system_proc: {self.system}")
        logger.debug2(f"Re portage_proc: {self.portage}")
    
    
    def __get_pid_dirs(self):
        """
        Return all the pid dir from /proc
        """
        logger = logging.getLogger(f'{self.logger_name}__get_pid_dirs::')
        if self.advanced_debug:
            logger.setLevel(logging.DEBUG2)
            
        logger.debug2("Get pid only directories from '/proc'.")
        listdir = pathlib.Path('/proc')
        for name in listdir.iterdir():
            logger.debug2(f"Inspect: {name}")
            if name.is_dir():
                logger.debug2(f"Validate directory: {name}")
                if self.pids_only.match(name.parts[-1]):
                    logger.debug2("Validate: Pid only and > 300"
                                   + " (kernel RESERVED_PIDS).")
                    yield name
                else:
                    logger.debug2(f"Reject: {name}: Not pid only or"
                                      " pid < 300 (kernel RESERVED_PIDS).")
            else:
                logger.debug2(f"Reject: {name}: Not dir, doesn't exist,"
                              + " broken symlink, permission errors.")
    
    
    def __get_content(self):
        """
        Return all content using __get_pid_dirs()
        """
        logger = logging.getLogger(f'{self.logger_name}__get_content::')
        if self.advanced_debug:
            logger.setLevel(logging.DEBUG2)
            
        uid = re.compile(r'^Uid:\s+(\d+)\s+.*$')
            
        for dirname in self.__get_pid_dirs():
            logger.debug2(f"Extract content from: {dirname}")
            try:
                # BUG https://stackoverflow.com/a/50958431/11869956
                # BUG https://bugs.python.org/issue12782
                # So for now use backslashes over parentheses
                # Should be fix in 3.9/3.10 WARNING
                # Parsing also 'status' file added ~0.02s
                with pathlib.Path(f'{dirname}/cmdline').open('rb') as cmdline,\
                        pathlib.Path(f'{dirname}/status').open('r') as status:
                    content = cmdline.read().decode().split('\x00')
                    content = ' '.join(content)
                    if content:
                        # Get uid from 'status' file
                        # From https://stackoverflow.com/a/5327812/11869956
                        for line in status:
                            if uid.match(line):
                                current = int(uid.match(line).group(1))
                                # Get the derive username
                                name = pwd.getpwuid(current).pw_name
                                logger.debug2("Extract successfully.")
                                yield (content, name, dirname)
                    else:
                        logger.debug2(f"Skip current content: '{content}', "
                                  " no data founded")
            # IOError exception when pid is terminate between getting the 
            # dir list and open each.
            except IOError as error:
                logger.debug(f"IOError: {error}, skipping...")
                continue
            except Exception as exc:
                logger.error(f"Got unexcept error: {exc},"
                                + "skipping...")
                continue 
    
    def __call__(self):
        """
        Check if specific process is running 
        using content from __get_content()
        """
        logger = logging.getLogger(f'{self.logger_name}check::')
        if self.advanced_debug:
            logger.setLevel(logging.DEBUG2)
        
        found = False
        internal_sync_syuppod = 0
        internal_sync_root = 0
        procs = ('world', 'system', 'sync', 'portage')
        for cmdline, name, dirname in self.__get_content():
            logger.debug2(f"Search from: '{cmdline}'.")
            for proc in procs:
                attr = getattr(self, proc)
                logger.debug2(f"Use '{proc}' re: {attr}")
                if attr.match(cmdline):
                    found = True
                    logger.debug2("Got positive match.")
                    if proc == 'world' or proc == 'system':
                        if self.pretend.match(cmdline):
                            found = False
                            logger.debug2("NOT validate the match:"
                                          + "pretend_opt.")
                    # For sync DONT match internals syncs
                    if proc == 'sync':
                        # TWO process is run using syuppod user (uid)
                        if name == 'syuppod' and internal_sync_syuppod == 0:
                            found = False
                            internal_sync_syuppod += 1
                            logger.debug("Skipping first internal sync running from"
                                         f" cmdline: '{cmdline}' as user: {name}"
                                         f" and using: {dirname}")
                        # The second process running as syuppod user
                        elif name == 'syuppod' and internal_sync_syuppod == 1:
                            found = False
                            internal_sync_syuppod += 1
                            logger.debug("Skipping Second internal sync running from"
                                         f" cmdline: '{cmdline}' as user: {name}"
                                         f" and using: {dirname}")
                        # Then, emerge --sync spread two process
                        # So if internal_sync_syuppod have been founded twice
                        # and this is the normal process 
                        # then two process running as root shoud be founded
                        elif ( internal_sync_syuppod > 0 and name == 'root' 
                              and internal_sync_root == 0 ):
                            found = False
                            internal_sync_root += 1
                            logger.debug("Skipping first internal sync running"
                                         f" from cmdline: '{cmdline}' as user: "
                                         f"{name} and using: {dirname}")
                        # Then third process...
                        elif ( internal_sync_syuppod > 0 and name == 'root' 
                              and internal_sync_root == 1 ):
                            found = False
                            internal_sync_root += 1
                            logger.debug("Skipping second internal sync running"
                                         f" from cmdline: '{cmdline}' as user: "
                                         f"{name} and using: {dirname}")
                        # There is a BUG ?
                        elif internal_sync_root > 2:
                            logger.warning(f"(Sync proc) When inspecting cmdline : '{cmdline}',"
                                           f" user: '{name}', dirname: '{dirname}'; "
                                           "got unexpected internal_sync_root > 2")
                        # Same here BUG ?
                        elif internal_sync_syuppod > 2:
                            logger.warning(f"(Sync proc) When inspecting cmdline : '{cmdline}',"
                                           f" user: '{name}', dirname: '{dirname}'; "
                                           "got unexpected internal_sync_syuppod > 2")
                
                if found:
                    logger.debug2("Validate the match.")
                    logger.debug(f"{proc} process running from cmdline:"
                                 f" '{cmdline}' as user: "
                                 f"{name} and using: {dirname}")
                    return { 'proc'  : proc, 
                    # dirname: will return an PosixPath object
                             'path'  : dirname } 
                logger.debug2("No positive match.")
        # Say what was looked for: 'no specific process' told nothing.
        logger.debug("No emerge running for: " + ', '.join(procs)
                     + " (pretend and syuppod's own sync excluded).")
        return False


# TODO Should we need logger ???
# Taken from https://gist.github.com/evansd/2346614
def on_parent_exit(signame='SIGTERM'):
    """
    Return a function to be run in a child process which will trigger SIGNAME
    to be sent when the parent process dies
    """
    PR_SET_PDEATHSIG = 1
    signum = getattr(signal, signame)
    def set_parent_exit_signal():
        # http://linux.die.net/man/2/prctl
        result = cdll['libc.so.6'].prctl(PR_SET_PDEATHSIG, signum)
        if result != 0:
            # BUG Look like this is not working 
            # mean : it raise but didn't got this error msg ...
            # TEST print to stderr 
            print(f'Error: prctl failed with error code: \'{result}\'.', file=sys.stderr)
            raise #PrCtlError('prctl failed with error code %s' % result)
    return set_parent_exit_signal


def _format_date(timestamp, opt):
    """
    Client helper for formatting date
    """
    # Default value
    display='medium'
    trans = { 
            ':s' :   'short',
            ':m' :   'medium',
            ':l' :   'long',
            ':f' :   'full'
            }
    # Parse opt to found if display has to be modified
    pattern = re.compile(r'^\w+(\:\w)?')
    for match in pattern.finditer(opt):
        if match.group(1):
            display = match.group(1)
            display = trans[display]
    
    # No locale= here on purpose: babel picks it up from the environment,
    # and the daemon has no business carrying one. Only the client
    # translates -- see the gettext setup at the top of client.py.
    mydate = format_datetime(int(timestamp), tzinfo=LOCALTZ, format=display)
    return mydate
