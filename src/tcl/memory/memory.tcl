#!/usr/local/bin/wish -f
#

namespace eval utdmemory {

  variable modeS 0
  variable questionS
  variable explanationS
  variable indirectionS 0
  variable answerS
  variable user_addrS 0
  variable user_answerS 0
  variable low_reS false
  variable addressS 0
  variable libpathS ./
  variable max_rangeS 0x2F
  variable optionS
  variable questionIdS 0

  # The fixed order of questions asked in test mode.  Each entry is
  # {mode indirection}, where mode matches the Mode radio buttons
  # (1 = address notation, 2 = C, 3 = Rust) and indirection is how many
  # times the contents are followed:
  #   0 -> ( addr )        1 -> (( addr ))        2 -> ((( addr )))
  # Add or remove entries to change the length of the test; nothing else
  # needs to be adjusted.
  variable testplanS {
    {1 0} {1 1} {1 2}
    {2 0} {2 1} {2 2}
    {3 0} {3 1} {3 2}
  }

  proc memory_defaults { } {
    variable optionS
    variable testplanS

    set optionS(test) ""
    set optionS(testport) ""
    set optionS(host) "fury.utdallas.edu"
    set optionS(netid) ""
    set optionS(test_name) "memory"
    set optionS(test_question) 0
    set optionS(question_number) 0
    set optionS(max_questions) [llength $testplanS]
    set optionS(max_tries) 2
    set optionS(seed) 3
    set optionS(debug) false
  }

  proc display {args} {

    variable low_reS
    variable addressS
    variable libpathS
    variable optionS
    variable modeS
    set routine ::utdmemory::display
    set msg ""
    set debug_flag false

    # Load default values so they can be changed on the command line.
    memory_defaults

    set num_args [llength $args]
    for {set i 0} {$i < $num_args} {incr i} {
      set arg_el [lindex $args $i]
      if {$arg_el == "-debug" } {
	set debug_flag true
	set optionS(debug) true
      } elseif {$arg_el == "-test" } {
	incr i
	if {$i < $num_args} {
	  set optionS(test) [lindex $args $i]
	} else {
	  utdmsg errmsg $routine "Missing argument to -test\n"
	  return ;
	}
      } elseif {$arg_el == "-testport" } {
	incr i
	if {$i < $num_args} {
	  set optionS(testport) [lindex $args $i]
	  set optionS(test) true
	} else {
	  utdmsg errmsg $routine "Missing argument to -testport\n"
	  return ;
	}
      } elseif {$arg_el == "-host" } {
	incr i
	if {$i < $num_args} {
	  set optionS(host) [lindex $args $i]
	} else {
	  utdmsg errmsg $routine "Missing argument to -host\n"
	  return ;
	}
      } elseif {$arg_el == "-message" } {
	incr i
	if {$i < $num_args} {
	  set msg [lindex $args $i]
	} else {
	  utdmsg errmsg $routine "Missing argument to -message\n"
	  return ;
	}
      } elseif {$arg_el == "-low_res" } {
	set low_reS true
      } elseif {$arg_el == "-libpath" } {
	incr i
	if {$i < $num_args} {
	  set libpathS [lindex $args $i]
	  utdmsg imsg $routine "Library path set to: $libpathS\n"
	} else {
	  utdmsg errmsg $routine "Missing argument to -libpath\n"
	  return ;
	}
      } else {
	utdmsg errmsg $routine "Unknown arguments: $args\n"
	utdmsg errmsg null "Supported arguments:-debug, -message, -low_res, -libpath, -test, -testport, -host\n"
	return ;
      }
    }
    set w .utdmemory

    # First make sure main dialog doesn't exist.
    if {[winfo exists $w]} {
      wm withdraw $w
      wm deiconify $w
      return ;
    }

    # In test mode the student has to identify themselves before anything
    # is drawn, and the answers go to the exam database instead of the
    # happy/sad splash screen.
    if {($optionS(test) != "")} {
      if {[catch {source [file join $libpathS login.tcl]} lmsg]} {
	utdmsg errmsg $routine "could not load login.tcl from $libpathS: $lmsg\n"
	exit 1
      }
      set netid [::utdmemory::test_login]
      if {$netid == ""} {
	utdmsg errmsg $routine "no net id supplied\n"
	exit 1
      }
      set optionS(netid) $netid
      set low_reS true
      set msg "UTD Memory Testing Tool:"
    }

    toplevel $w  \
      -background {lightgray} \
      -highlightbackground {lightgray}

    # Window manager configurations
    # wm minsize $w 9 10
    # wm sizefrom $w program
    # wm positionfrom $w program
    if {($optionS(test) != "")} {
      wm title $w {Memory Testing Tool}
    } else {
      wm title $w {Memory Practice Tool}
    }
    wm protocol $w WM_DELETE_WINDOW utdexit
    # We create the frame and the two ScrolledListBox widgets
    # at the top of the dialog box
    #
    frame $w.labframe -borderwidth 1 -relief raised
    if {$msg != ""} {
      set msg_width [string length $msg]
      label $w.labframe.lab -text $msg -width $msg_width
    } else {
      label $w.labframe.lab -text "UTD Memory Practice Tool:" -width 46
    }
    set fdata [frame $w.memory -relief raised -bd 1]

    package require tablelist

    option add *memory.tbl.activeStyle  frame
    option add *memory.tbl.setGrid      yes
    option add *memory.tbl.background   gray96
    option add *memory.tbl.stripeBackground  #e0e8f0
    option add *memory.tbl*selectBackground navy
    option add *memory.tbl*selectForeground white
    option add *memory.tbl*Entry.background ivory

    set tbl $fdata.tbl
    set vsb $fdata.vsb
    set hsb $fdata.hsb
    set fields {0 " " left \
10 "Offset" center \
10 "0" center \
10 "1" center \
10 "2" center \
10 "3" center \
10 "4" center \
10 "5" center \
10 "6" center \
10 "7" center \
10 "8" center \
10 "9" center \
10 "A" center \
10 "B" center \
10 "C" center \
10 "D" center \
10 "E" center \
10 "F" center }

    if {$low_reS} {
      set table_height 5
    } else {
      set table_height 10
    }

    tablelist::tablelist $tbl -columns $fields -height $table_height \
      -xscrollcommand [list $hsb set] -yscrollcommand [list $vsb set]
    scrollbar $vsb -orient vertical   -command [list $tbl yview]
    scrollbar $hsb -orient horizontal -command [list $tbl xview]

    table_build_data $tbl

    label $fdata.question -text "Question: Click the New Question button to start the program questions?" \
      -textvariable ::utdmemory::questionS 

    label $fdata.explanation -text "Explanation:" \
      -textvariable ::utdmemory::explanationS 


    set finfo [frame $fdata.answer -borderwidth 1 -relief raised]
    label $finfo.qlab -text "Your Answer: "
    entry $finfo.answer -textvariable ::utdmemory::answerS

    tixComboBox $finfo.fmat -label "Format:" -dropdown true \
      -editable false -variable ::utdmemory::formatS
    $finfo.fmat insert end binary
    $finfo.fmat insert end decimal
    $finfo.fmat insert end hexadecimal
    $finfo.fmat insert end complement2
    tixSetSilent $finfo.fmat hexadecimal

    pack $finfo.qlab -side left
    pack $finfo.answer -side left -fill x -expand true
    pack $finfo.fmat -side right

    tixComboBox $fdata.endian -label "Endianness:" -dropdown true \
      -command "::utdmemory::update_mode $w" \
      -editable false -variable ::utdmemory::endianS

    if {($optionS(test) != "")} {
      # One choice only: the test is marked against this setting.
      set endian [::utdmemory::get_user_setup $optionS(netid) Endian Big]
      $fdata.endian insert end $endian
      tixSetSilent $fdata.endian $endian
    } else {
      $fdata.endian insert end Big
      $fdata.endian insert end Little
      tixSetSilent $fdata.endian Big
    }

    tixComboBox $fdata.word -label "Machine Word Size:" -dropdown true \
      -command "::utdmemory::update_mode $w" \
      -editable false -variable ::utdmemory::wordS

    if {($optionS(test) != "")} {
      set machine_word [::utdmemory::get_user_setup $optionS(netid) MachineSize 4]
      switch $machine_word {
	1 {
	  $fdata.word insert end "8bits 1B"
	  tixSetSilent $fdata.word "8bits 1B"
	}
	2 {
	  $fdata.word insert end "16bits 2B"
	  tixSetSilent $fdata.word "16bits 2B"
	}
	8 {
	  $fdata.word insert end "64bits 8B"
	  tixSetSilent $fdata.word "64bits 8B"
	}
	default {
	  $fdata.word insert end "32bits 4B"
	  tixSetSilent $fdata.word "32bits 4B"
	}
      }
    } else {
      $fdata.word insert end "8bits 1B"
      $fdata.word insert end "16bits 2B"
      $fdata.word insert end "24bits 3B"
      $fdata.word insert end "32bits 4B"
      $fdata.word insert end "64bits 8B"
      tixSetSilent $fdata.word "32bits 4B"
    }

    tixComboBox $fdata.aligned -label "Alignment:" -dropdown true \
      -editable false -variable ::utdmemory::alignedS

    if {($optionS(test) != "")} {
      $fdata.aligned insert end aligned
    } else {
      $fdata.aligned insert end aligned
      $fdata.aligned insert end unaligned
    }
    tixSetSilent $fdata.aligned aligned

    set fmode [frame $fdata.mode -borderwidth 1 -relief flat]
    label $fmode.modelab -text "Mode: "
    radiobutton $fmode.basic \
      -command "::utdmemory::update_mode $w" \
      -foreground {black} \
      -text {Basic} \
      -value {0} \
      -variable ::utdmemory::modeS

    radiobutton $fmode.pointer \
      -command "::utdmemory::update_mode $w" \
      -foreground {black} \
      -text {Pointers} \
      -value {1} \
      -variable ::utdmemory::modeS

    radiobutton $fmode.clang \
      -command "::utdmemory::update_mode $w" \
      -foreground {black} \
      -text {C} \
      -value {2} \
      -variable ::utdmemory::modeS

    radiobutton $fmode.rlang \
      -command "::utdmemory::update_mode $w" \
      -foreground {black} \
      -text {Rust} \
      -value {3} \
      -variable ::utdmemory::modeS

    pack $fmode.modelab -side left -fill x -expand true
    pack $fmode.basic -side left
    pack $fmode.pointer -side left
    pack $fmode.clang -side left
    pack $fmode.rlang -side left

    if {($optionS(test) != "")} {
      # The test plan decides the mode, so the student cannot change it.
      $fmode.basic configure -state disabled
      $fmode.pointer configure -state disabled
      $fmode.clang configure -state disabled
      $fmode.rlang configure -state disabled
    }

    grid $tbl -row 0 -column 0 -columnspan 2 -sticky news
    grid $vsb -row 0 -column 2 -sticky ns
    grid $hsb -row 1 -column 0 -columnspan 2 -sticky ew
    if {$low_reS} {
      grid $fdata.endian -row 2 -column 0 -sticky news -pady 0
      grid $fdata.aligned -row 2 -column 1 -sticky news -pady 0
      grid $fdata.word -row 3 -column 0 -sticky news -pady 0
      grid $fdata.mode -row 3 -column 1 -sticky news -pady 0
      grid $fdata.question -row 4 -column 0 -sticky news -pady 0
      grid $fdata.explanation -row 5 -column 0 -sticky news -pady 0
      grid $finfo -row 6 -column 0 -columnspan 2 -sticky news -pady 0
    } else {
      grid $fdata.endian -row 2 -column 0 -sticky news -pady 30
      grid $fdata.aligned -row 2 -column 1 -sticky news -pady 30
      grid $fdata.word -row 3 -column 0 -sticky news -pady 30
      grid $fdata.mode -row 3 -column 1 -sticky news -pady 30
      grid $fdata.question -row 4 -column 0 -sticky news -pady 30
      grid $fdata.explanation -row 5 -column 0 -sticky news -pady 30
      grid $finfo -row 6 -column 0 -columnspan 2 -sticky news -pady 30
    }
    grid rowconfigure    $fdata 0 -weight 1
    grid columnconfigure $fdata 0 -weight 1
    grid propagate $fdata 1 

    tixButtonBox $w.buttons -orientation horizontal
    $w.buttons add new -text "New Question" -command "::utdmemory::new_question $w"
    if {($optionS(test) != "")} {
      $w.buttons add check -text "Send Answer" -command "::utdmemory::check_answer $w"
      $w.buttons add show -text "Status" -command "::utdmemory::show_status false"
      # No "New Random Memory" button: the memory the student is being
      # marked against must not change underneath the recorded answers.
    } else {
      $w.buttons add check -text "Check Answer" -command "::utdmemory::check_answer $w"
      $w.buttons add show -text "Show Answer" -command "::utdmemory::show_answer $w"
      $w.buttons add random -text "New Random Memory" -command "::utdmemory::random_mem $w"
    }
    $w.buttons add fonts -text "Fonts" -command "::utdfonts::display"

    # pack widget top level window
    pack $w.labframe.lab -side left
    pack $w.labframe -side top -fill x -anchor center
    pack $w.memory -side top -anchor w -padx 0 -fill both -expand yes
    pack $w.buttons -side top -fill x

    if {($optionS(test) != "")} {
      update
      test_init_memory $w
    }

  }

  # ------------------------------------------------------------------
  #  Test mode support
  # ------------------------------------------------------------------

  proc update_message {msg} {
    variable questionS
    .utdmemory.memory.question configure -foreground red
    set questionS $msg
  }

  # Turn a net id into a repeatable integer seed, so a student who closes
  # the tool and opens it again sees exactly the same memory contents.
  proc netid_seed {netid} {
    set sum 0
    foreach ch [split $netid ""] {
      scan $ch %c code
      set sum [expr {(($sum * 131) + $code) % 1000003}]
    }
    if {$sum == 0} {
      set sum 7
    }
    return $sum
  }

  # Fill the table once, from the student's own seed.  Pointer semantics
  # (mode 1) are used so every stored value is a valid, aligned address
  # inside the table and the indirection questions always resolve.
  proc test_init_memory {win} {
    variable optionS
    variable modeS

    set optionS(seed) [::utdmemory::get_user_setup $optionS(netid) MemSeed \
			   [netid_seed $optionS(netid)]]
    set save_mode $modeS
    set modeS 1
    expr {srand($optionS(seed))}
    random_mem $win
    set modeS $save_mode
    reset_table_colors $win
  }

  # The address for a given question number.  The generator is re-seeded
  # from the student's seed and the question number, so question 5 is the
  # same question in every session no matter how it was reached.
  proc test_address {qnum word_size} {
    variable optionS
    variable max_rangeS

    expr {srand($optionS(seed) + ($qnum * 7919))}
    set max_word [expr {int($max_rangeS / $word_size)}]
    set word_index [rand_range 0 $max_word]
    return [expr {$word_index * $word_size}]
  }

  # Report what is already on record for the question now being shown.
  proc test_report_previous { } {
    variable optionS
    variable questionS

    set tries [get_test_field $optionS(netid) $optionS(question_number) tries]
    if {$tries <= 0} {
      return ;
    }
    set correct_flag [get_test_field $optionS(netid) $optionS(question_number) correct]
    set answer_val [get_test_field $optionS(netid) $optionS(question_number) answer]
    if {$tries >= $optionS(max_tries)} {
      if {$correct_flag} {
	update_message "$questionS\nYou have exceeded your number of tries for question:$optionS(question_number). Your answer $answer_val is correct."
      } else {
	update_message "$questionS\nYou have exceeded your number of tries for question:$optionS(question_number). Your answer $answer_val is wrong."
      }
    } else {
      if {$correct_flag} {
	update_message "$questionS\nYour previous answer $answer_val is correct."
      } else {
	update_message "$questionS\nYour previous answer $answer_val is wrong."
      }
    }
  }

  proc show_status {msg_only_flag} {
    variable optionS

    set num_answered 0
    set num_correct 0
    for {set q 1} {$q <= $optionS(max_questions)} {incr q} {
      set tries [get_test_field $optionS(netid) $q tries]
      if {$tries > 0} {
	incr num_answered
	set correct_flag [get_test_field $optionS(netid) $q correct]
	if {$correct_flag} {
	  incr num_correct
	}
      }
    }
    set msg "Status: You have answered $num_correct correctly out of $num_answered attempted."
    if {$msg_only_flag} {
      set_test_field $optionS(netid) qscore answer $num_correct
      return $msg
    }
    update_message $msg
  }

  # Everything answered, or out of tries on everything?
  proc test_complete { } {
    variable optionS

    for {set qnum 1} {$qnum <= $optionS(max_questions)} {incr qnum} {
      set tries [get_test_field $optionS(netid) $qnum tries]
      if {$tries <= 0} {
	return false
      }
      if {$tries < $optionS(max_tries)} {
	set correct_flag [get_test_field $optionS(netid) $qnum correct]
	if {!($correct_flag)} {
	  update_message "You still can modify question:$qnum"
	  update
	  after 3000
	  return false
	}
      }
    }
    return true
  }

  proc get_machine_size { } {
    variable wordS
    set val [lindex $wordS 1]
    set slen [string length $val]
    if {$slen > 1} {
      set smax [expr $slen -2]
      set msize [string range $val 0 $smax]
      return $msize
    }
    return 1
  }


  proc empty_string { val } { 
    return "" 
  }

  proc get_byte_contents { tbl address } {
    variable max_rangeS

    if {$address > $max_rangeS} {
      puts stderr "out of range of memory table"
      return " "
    }
    set faddress [format %04X $address]
    set flen [string length $faddress] 
    set offset_idx [expr $flen - 1]
    set rowend [expr $offset_idx - 1]
    set row [string range $faddress 0 $rowend]
    set offset [string range $faddress $offset_idx $offset_idx]
    set offset "0x${offset}"
    # Table is offset by 1, 2 to account for headings
    set tablerow [expr $row + 1]
    set tablecol [expr $offset + 2]
    # puts stderr "$address $faddress $tablerow $tablecol $offset"
    set contents [$tbl cellcget $tablerow,$tablecol -text]
    return $contents
  }

  proc set_byte_contents { tbl address val } {
    variable max_rangeS

    if {$address > $max_rangeS} {
      puts stderr "out of range of memory table"
      return
    }
    set faddress [format %04X $address]
    set flen [string length $faddress] 
    set offset_idx [expr $flen - 1]
    set rowend [expr $offset_idx - 1]
    set row [string range $faddress 0 $rowend]
    set offset [string range $faddress $offset_idx $offset_idx]
    set offset "0x${offset}"
    # Table is offset by 1, 2 to account for headings
    set tablerow [expr $row + 1]
    set tablecol [expr $offset + 2]
    # puts stderr "$address $faddress $tablerow $tablecol $offset"
    $tbl cellconfigure $tablerow,$tablecol -text $val
  }

  proc set_byte_color { tbl address color } {
    variable max_rangeS

    if {$address > $max_rangeS} {
      return
    }
    set faddress [format %04X $address]
    set flen [string length $faddress] 
    set offset_idx [expr $flen - 1]
    set rowend [expr $offset_idx - 1]
    set row [string range $faddress 0 $rowend]
    set offset [string range $faddress $offset_idx $offset_idx]
    set offset "0x${offset}"
    # Table is offset by 1, 2 to account for headings
    set tablerow [expr $row + 1]
    set tablecol [expr $offset + 2]
    # puts stderr "$address $faddress $tablerow $tablecol $offset"
    # set color [$tbl cellcget $tablerow,$tablecol -background]
    # puts stderr "$address $faddress $tablerow $tablecol $offset color:$color"
    $tbl cellconfigure $tablerow,$tablecol -background $color
  }

  proc table_build_data {tbl} {
    $tbl delete 0 end
    $tbl insert end [list "Address" " " Data Data Data Data Data Data Data Data Data Data Data Data Data Data Data Data]
    $tbl insert end [list 0x0 " " 0x00 0x02 0x2B 0x4F 0x00 0x00 0x00 0x1C 0x00 0x00 0x01 0x00 0x05 0x04 0x03 0x02]
    $tbl insert end [list 0x10 " "  0x10 0x10 0x11 0x12 0x00 0x00 0x00 0x00 0x00 0x00 0x01 0x00 0x3D 0x00 0x1C 0x2F]
    $tbl insert end [list 0x20 " " 0x00 0xFF 0x3E 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x01 0x00 0x1F 0xFF 0x03 0x02]
  }

  proc rand_range {min max} { 
    return [expr int(rand()*($max-$min+1)) + $min] 
  }

  proc new_question {win} {
    variable modeS
    variable alignedS
    variable questionS
    variable explanationS
    variable addressS
    variable user_addrS
    variable max_rangeS
    variable indirectionS
    variable optionS
    variable questionIdS
    variable testplanS

    .utdmemory.memory.question configure -foreground black

    if {$alignedS == "aligned"} {
      set word_size [get_machine_size]
    } else {
      set word_size 1
    }
    reset_table_colors $win

    if {($optionS(test) != "")} {
      # ---- test mode: a fixed sequence, the same for every session ----
      incr optionS(question_number)
      if {$optionS(test_question) == 0} {
	set optionS(test_question) 1
      } else {
	incr optionS(test_question)
      }
      set questionIdS $optionS(test_question)
      if {$questionIdS > $optionS(max_questions)} {
	# Wrapped past the last question: either the test is over, or
	# there is still something the student may come back to.
	set optionS(test_question) 1
	set questionIdS 1
	set optionS(question_number) 1
	if {[test_complete]} {
	  set m [show_status true]
	  update_message "Test complete. Thank you. $m\nPlease wait 20 seconds for program to close\n"
	  update
	  after 20000
	  catch {exam close}
	  exit 0
	}
      }
      set spec [lindex $testplanS [expr {$questionIdS - 1}]]
      set modeS [lindex $spec 0]
      set indirectionS [lindex $spec 1]
      set address [format %02X [test_address $optionS(question_number) $word_size]]
      set addressS "0x${address}"
    } else {
      set max_range $max_rangeS
      set max_word [expr int(($max_range / $word_size))]
      set word_index [rand_range 0 $max_word]
      set address [expr $word_index * $word_size]
      set address [format %02X $address]
      if {$user_addrS != 0} {
	set address $user_addrS
      }
      set addressS "0x${address}"
      if {$modeS > 0} {
	set indirectionS [rand_range 0 2]
      } else {
	set indirectionS 0
      }
    }

    if {$modeS == 3} {
      set var_choices "a b conv argv myarray myaddress buffer edge node"
      set num_vars [llength $var_choices]
      incr num_vars -1
      set var_idx [rand_range 0 $num_vars]
      set varname [lindex $var_choices $var_idx]
      set questionS "Question: Given the following Rust definitions: "
      if {$word_size == 8} {
	set vsize "i64"
      } elseif {$word_size == 4} {
	set vsize "i32"
      } elseif {$word_size == 3} {
	utdmsg errmsg "new_question" "Invalid word size for C\n"
	return ;
      } elseif {$word_size == 2} {
	set vsize "i16"
      } else {
	set vsize "i8"
      }

      if {$indirectionS == 2} {
	append questionS "\nlet ${varname}: $vsize ;\n"
	append questionS "let ${varname}1: &${vsize} = &${varname} ;\n"
	append questionS "let ${varname}2: &&${vsize} = &${varname}1 ;\n"
	append questionS "What is the value of \'${varname}\'"
	set varsuffix 2
      } elseif {$indirectionS == 1} {
	append questionS "\nlet ${varname}: ${vsize} ;\n"
	append questionS "let ${varname}1: &${vsize} = &${varname} ;\n"
	append questionS "What is the value of \'*${varname}\'"
	set varsuffix 1
      } else {
	append questionS "\nlet ${varname}: $vsize ;\nWhat is the value of \'${varname}\'"
	set varsuffix ""
      }
      append questionS " if the compiler/linker locates the variable ${varname}${varsuffix} @ $addressS?"
    } elseif {$modeS == 2} {
      set var_choices "a b conv argv myarray myaddress buffer edge node"
      set num_vars [llength $var_choices]
      incr num_vars -1
      set var_idx [rand_range 0 $num_vars]
      set varname [lindex $var_choices $var_idx]
      set questionS "Question: Given the following C definitions: "
      if {$word_size == 8} {
	set vsize "long long"
      } elseif {$word_size == 4} {
	set vsize "long"
      } elseif {$word_size == 3} {
	utdmsg errmsg "new_question" "Invalid word size for C\n"
	return ;
      } elseif {$word_size == 2} {
	set vsize "short"
      } else {
	set vsize "unsigned char"
      }

      if {$indirectionS == 2} {
	append questionS "\n$vsize **${varname} ;\nWhat is the value of \'**${varname}\'"
      } elseif {$indirectionS == 1} {
	append questionS "\n$vsize *${varname} ;\nWhat is the value of \'*${varname}\'"
      } else {
	append questionS "\n$vsize ${varname} ;\nWhat is the value of \'${varname}\'"
      }
      append questionS " if the compiler/linker locates the variable @ $addressS?"
    } else {
      if {$indirectionS == 2} {
	set questionS "Question: What is the indirect indirect contents of the address: $addressS or (((${addressS}))) or MEM\[MEM\[MEM\[${addressS}]]]?"
      } elseif {$indirectionS == 1} {
	set questionS "Question: What is the indirect contents of the address: $addressS or ((${addressS})) or MEM\[MEM\[${addressS}]]?"
      } else {
	set questionS "Question: What is the contents of the address: $addressS or (${addressS}) or MEM\[${addressS}]?"
      }
    }
    set explanationS "Explanation:"

    if {($optionS(test) != "")} {
      set explanationS "Question $optionS(question_number) of $optionS(max_questions)"
      test_report_previous
    }

  }

  proc reset_table_colors {win} {
    variable max_rangeS

    set tbl "$win.memory.tbl"
    set num_rows [$tbl size]
    set num_cols [$tbl columncount]
    for {set tablerow 0} {$tablerow < $num_rows} {incr tablerow} {
      if {([expr {$tablerow % 2}] == 0)} {
	set color white
      } else {
	set color #e0e8f0
      }
      for {set tablecol 0} {$tablecol < $num_cols} {incr tablecol} {
	$tbl cellconfigure $tablerow,$tablecol -background $color
      }
    }
  }

  proc get_contents {start_address word_size tbl color} {
    variable endianS

    set end_address [expr $start_address + $word_size - 1]
    set contents "0x"
    if {$endianS == "Big"} {
      for {set addr $start_address} {$addr <= $end_address} {incr addr} {
	set val [get_byte_contents $tbl $addr]
	append contents [strip_hex_format $val]
	if {$color != ""} {
	  set_byte_color $tbl $addr $color
	}
      }
    } else {
      for {set addr $end_address} {$addr >= $start_address} {incr addr -1} {
	set val [get_byte_contents $tbl $addr]
	append contents [strip_hex_format $val]
	if {$color != ""} {
	  set_byte_color $tbl $addr $color
	}
      }
    }
    return $contents
  }

  proc calc_answer {win contents1_var contents2_var contents3_var color_flag} {
    variable addressS
    variable endianS
    variable indirectionS
    variable user_answerS
    upvar $contents1_var contents1
    upvar $contents2_var contents2
    upvar $contents3_var contents3

    set contents1 ""
    set contents2 ""
    set contents3 ""

    if {$user_answerS != 0} {
      return $user_answerS
    }

    set tbl "$win.memory.tbl"
    set word_size [get_machine_size]

    if {$color_flag} {
      set color red
    } else {
      set color ""
    }
    set contents1 [get_contents $addressS $word_size $tbl $color]
    set contents $contents1
    if {$indirectionS >= 1} {
      if {$color_flag} {
	set color magenta
      } else {
	set color ""
      }
      set contents2 [get_contents $contents $word_size $tbl $color]
      set contents $contents2
    }
    if {$indirectionS >= 2} {
      if {$color_flag} {
	set color green
      } else {
	set color ""
      }
      set contents3 [get_contents $contents $word_size $tbl $color]
      set contents $contents3
    }
    return $contents

  }

  proc strip_hex_format { val } {
    set xchar [string index $val 1]
    if {$xchar == "x"} {
      set val [string range $val 2 end]
    }
    return $val
  }

  proc dec2bin x {
    set ret [string trimleft [string map {0 {000} 1 {001} 2 {010} 3 {011} 4 {100} 5 {101} 6 {110} 7 {111}} [format %o $x]] 0]
    if {$ret == ""} {
      set ret 0
    }
    return $ret
  }

  # SPEC : Get the 2's complement rappresentation 
  proc complement2 { hexval } {
    set slen [string length $hexval]
    if {$slen <= 4} {
      set decimal [expr $hexval + 0]
      if {$decimal <= 127} {
	return $decimal
      } else {
	return [expr $decimal - 256]
      }
    } else {
      set a [binary format s $hexval]
      binary scan $a s b
      return $b
    }
  }

  proc show_answer {win} {
    variable formatS
    variable answerS
    variable explanationS

    set contents [calc_answer $win con1 con2 con3 true]
    set answerS $contents
    if {$formatS != "hexadecimal"} {
      set answerS [expr $answerS + 0]
      if {$formatS == "binary"} {
	set answerS [dec2bin $answerS]
      } elseif {$formatS == "complement2"} {
	set answerS [complement2 $answerS]
      }
    } 
    if {$con3 != ""} {
      set explanationS "Explanation: The contents of the first memory fetch \
is in red and its value is $con1.\nThe contents of ($con1) is shown by the \
magenta addresses and yields $con2.\nThe contents of ($con2) is shown by the \
green addresses\n"
    } elseif {$con2 != ""} {
      set explanationS "Explanation: The contents of the first memory fetch \
is in red and its value is $con1.\nThe contents of ($con1) is shown by the \
magenta addresses\n"
    } else {
      set explanationS "Explanation: The addresses involved in obtaining data contents are highlighted in red"
    }
    return $contents
  }

  proc correct_msg { } {
    puts stderr "correct"
    splash true
  }

  proc wrong_msg { } {
    puts stderr "wrong"
    splash false
  }

  proc check_answer {win} {
    variable formatS
    variable answerS
    variable optionS

    set user_val $answerS
    set contents [calc_answer $win con1 con2 con3 false]
    set xchar [string index $user_val 1]

    set tries 0
    if {($optionS(test) != "")} {
      set tries [get_test_field $optionS(netid) $optionS(question_number) tries]
      if {$tries >= $optionS(max_tries)} {
	set correct_flag [get_test_field $optionS(netid) $optionS(question_number) correct]
	set answer_val [get_test_field $optionS(netid) $optionS(question_number) answer]
	if {$correct_flag} {
	  update_message "You have exceeded your number of tries for question:$optionS(question_number). Your answer $answer_val is correct."
	} else {
	  update_message "You have exceeded your number of tries for question:$optionS(question_number). Your answer $answer_val is wrong."
	}
	return ;
      }
    }

    set correct_flag false
    if {$xchar == "x"} {
      # both are in hexadecimal
      if {$user_val == $contents} {
	set correct_flag true
      }
    } elseif {$formatS == "binary"} {
      set contents_dec [expr $contents + 0]
      set contents_bin [dec2bin $contents_dec]
      # puts stderr "user:$user_val contents: $contents_bin"
      if {$user_val == $contents_bin} {
	set correct_flag true
      }
    } elseif {$formatS == "complement2"} {
      set contents_dec [expr $contents + 0]
      set contents2 [complement2 $contents_dec]
      # puts stderr "user:$user_val contents: $contents_bin"
      if {$user_val == $contents2} {
	set correct_flag true
      }
    } else {
      # assume decimal
      set contents_dec [expr $contents + 0]
      if {$contents_dec == $user_val} {
	set correct_flag true
      }
    }

    # The splash tells the student right or wrong, exactly as it does in
    # practice mode and in the cache tool.
    if {$correct_flag} {
      correct_msg
    } else {
      wrong_msg
    }

    if {($optionS(test) != "")} {
      incr tries
      set_test_field $optionS(netid) $optionS(question_number) tries $tries
      set_test_field $optionS(netid) $optionS(question_number) answer $user_val
      set_test_field $optionS(netid) $optionS(question_number) correct $correct_flag
      if {$correct_flag} {
	set answerS ""
	new_question $win
      } else {
	set remaining [expr {$optionS(max_tries) - $tries}]
	if {$remaining > 0} {
	  update_message "Answer recorded for question:$optionS(question_number). That is not correct; you have $remaining try left."
	} else {
	  update_message "Answer recorded for question:$optionS(question_number). That is not correct and you have no tries left."
	}
      }
    }
  }

  proc random_mem {win} {
    variable modeS
    variable max_rangeS
    variable endianS
    set tbl "$win.memory.tbl"

    set memsize [get_machine_size]
    if {$modeS > 0} {
      set range [expr $max_rangeS / $memsize]
      # puts stderr "range: $range"
    } else {
      set range 255
      set memsize 1
    }
    # puts stderr "memsize: $memsize"
    for {set addr 0} {$addr <= $max_rangeS} {incr addr $memsize} {
      set next_address [expr {$addr + $memsize}]
      if {$endianS == "Big"} {
	for {set a $addr} {$a < $next_address} {incr a} {
	  set new_data 0
	  set new_hex_data [format %02X $new_data]
	  set new_byte_val "0x${new_hex_data}"
	  set_byte_contents $tbl $a $new_byte_val
	}
	set a [expr {$next_address - 1}]
	set new_data [rand_range 0 $range]
	set new_data [expr {$new_data * $memsize}]
	set new_hex_data [format %02X $new_data]
	set new_byte_val "0x${new_hex_data}"
	set_byte_contents $tbl $a $new_byte_val

      } else {
	set new_data [rand_range 0 $range]
	set new_data [expr {$new_data * $memsize}]
	set new_hex_data [format %02X $new_data]
	set new_byte_val "0x${new_hex_data}"
	set_byte_contents $tbl $addr $new_byte_val
	for {set a [expr {$addr + 1}]} {$a < $next_address} {incr a} {
	  set new_data 0
	  set new_hex_data [format %02X $new_data]
	  set new_byte_val "0x${new_hex_data}"
	  set_byte_contents $tbl $a $new_byte_val
	}
      }
    }
  }

  proc update_mode { w args } {
    variable modeS
    variable optionS
    if {$modeS > 0} {
      set fdata $w.memory
      tixSetSilent $fdata.aligned aligned
    }
    if {($optionS(test) != "")} {
      # The memory is part of the question during a test, so re-selecting a
      # setting must not generate new contents.
      return ;
    }
    random_mem $w
  }

  proc splash { correct_flag } {
    variable libpathS

    if {[winfo exists .splash]} {
      wm withdraw .splash
      wm deiconify .splash
      return ;
    }
    # wm withdraw .
    #
    wm deiconify .
    toplevel .splash -bd 3 -relief raised
    set sw [winfo screenwidth .]
    set sh [winfo screenheight .]
    set libpath ./
    if {$correct_flag} {
      image create photo splash \
	      -file [ file join $libpathS good.gif ]
    } else {
      image create photo splash \
	      -file [ file join $libpathS incorrect.gif ]
    }
    label .splash.im -image splash -bd 1 -relief sunken
    set ih [image height splash]
    set iw [image width splash]
    set x [expr {($sw - $iw) /2}]
    set y [expr {($sh - $ih) /2}]
    wm geometry .splash +$x+$y
    if {$correct_flag} {
      wm title .splash "Congratulations!  Good work!"
    } else {
      wm title .splash "Sorry, try again!"
    }
    # Can't use overrideredict because of a bug with raise.
    # wm overrideredirect .splash 1
    pack  .splash.im -side top -expand true -fill both
    raise .splash .
    wm withdraw .
    update idletasks
    after 2000 { catch { destroy .splash } }
  }

  proc dump_table { } {
    set win .utdmemory
    set tbl "$win.memory.tbl"
    set range 47
    set memsize 1
    set fp [open "table_info" w]
    if {$fp == ""} {
      utdmsg errmg dump_table "could not open table_info for writing.\n"
      return
    }
    puts $fp "Main memory"
    puts $fp "\\tiny"
    puts $fp "\\begin{center}"
    puts $fp "\\begin{tabular}{ |c||c|c|c|c|c|c|c|c|c|c|c|c|c|c|c|c| }\\hline"
    puts $fp "Address & Data & Data & Data & Data & Data & Data & Data & Data & Data & Data & Data & Data & Data & Data & Data & Data \\\\ \\hline"
    puts $fp "Offset  &  0 & 1 & 2 & 3 & 4 & 5 & 6 & 7 & 8 & 9 & A & B & C & D & E & F \\\\ \\hline"
    for {set addr 0} {$addr <= $range} {incr addr $memsize} {
      set val [get_byte_contents $tbl $addr]
      if {($addr % 16) == 0} {
	puts -nonewline $fp "0x[format %02X $addr]"
      }
      puts -nonewline $fp " & $val"
      if {([expr ($addr+1) % 16]) == 0} {
	puts $fp " \\\\ \\hline"
      }
    }
    puts $fp "\\hline"
    puts $fp "\\end{tabular}"
    puts $fp "\\end{center}"
    puts $fp ""
    puts $fp "\\normalsize"
    puts stderr "table info written"
    close $fp
  }

}


set args [utdscript_args]
set args [string trimright $args]
set num_args [llength $args]
for {set i 0} {$i < $num_args} {incr i} {
  set arg_el [lindex $args $i]
  # puts stderr "arg_el($i): $arg_el"
  if {$arg_el == "debug" } {
    set debug_flag on
    puts stdout "debug mode enabled.\n"
    puts stderr "args: $args num: $num_args"
    flush stdout
    lappend options "-debug"
  } elseif {($arg_el == "low_res") || ($arg_el == "lowres")} {
    lappend options "-low_res"
  } elseif {$arg_el == "libpath" } {
    incr i
    if {$i < $num_args} {
      lappend options "-libpath"
      lappend options [lindex $args $i]
    } else {
      utdmsg errmsg "mempractice" "Missing argument to libpath\n"
      exit 1 ;
    }
  } elseif {$arg_el == "test" } {
    incr i
    if {$i < $num_args} {
      lappend options "-test"
      lappend options [lindex $args $i]
    } else {
      utdmsg errmsg "mempractice" "Missing argument to test\n"
      exit 1 ;
    }
  } elseif {$arg_el == "testport" } {
    incr i
    if {$i < $num_args} {
      lappend options "-testport"
      lappend options [lindex $args $i]
    } else {
      utdmsg errmsg "mempractice" "Missing argument to testport\n"
      exit 1 ;
    }
  } elseif {$arg_el == "host" } {
    incr i
    if {$i < $num_args} {
      lappend options "-host"
      lappend options [lindex $args $i]
    } else {
      utdmsg errmsg "mempractice" "Missing argument to host\n"
      exit 1 ;
    }
  } elseif {($arg_el == "help") || ($arg_el == "-help")} {
    utdmsg imsg null "Usage:\n"
    utdmsg imsg null "  memory.tcl \[low_res | libpath <path> | test <database>] | testport <port>\n\n"
    after 5000 ;
    exit 0
  }
}

utdmsg imsg null "\nMemory Practice Program Version 2.4\n"

# ::utdmemory::display -libpath /home/cad/ee4304/memory
if {[info exists options]} {
  eval ::utdmemory::display $options
} else {
  eval ::utdmemory::display
}
wm withdraw .
