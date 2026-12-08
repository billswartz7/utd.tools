# $Log: login.tcl,v $
# Revision 1.2  2026/11/04 00:25:40  billswartz7
# Added ability to login to a remote database.
#
# Revision 1.1  2026/11/03 22:29:56  billswartz7
# Initial revision
#
# Revision 1.1  2026/11/02  bill
# Initial revision.  Test-mode login and result storage for the memory
# practice tool.  This is the cache tool's login.tcl (src/tcl/cache/login.tcl)
# with the namespace changed to ::utdmemory so the two tools can keep
# separate state while sharing the same exam database.
#
# package require sqlite3

namespace eval ::utdmemory {

  proc send_query_to_host {host port query} {
      if {[catch {socket $host $port} sock]} {
	  return [list ERROR "Could not connect to server: $sock"]
      }
      fconfigure $sock -buffering line -blocking 1

      # Send the SQL query as a single line
      puts $sock $query
      flush $sock

      # Read the response line
      gets $sock raw_response
      close $sock

      set response $raw_response
      if {$raw_response != ""} {
	set status [lindex $raw_response 0]
	if {$status == "OK"} {
	  set response [lindex $raw_response 1]
	}
      }


      return $response
  }

  proc send_query {query} {
      variable optionS

      set response [send_query_to_host $optionS(host) $optionS(testport) $query]
      return $response
  }

  proc open_db {filename} {
    variable dbS
    variable optionS
    set routine "::utdmemory::open_db"
    if {$optionS(debug)} {
      if {$optionS(testport) != ""} {
	puts stderr "opening sqlite3 database on host:$optionS(host):$optionS(testport)..."
      } else {
	puts stderr "opening sqlite3 database $filename..."
      }
    }
    if {$optionS(testport) != ""} {
      set read_sql "SELECT * FROM exam LIMIT 5;"
      set reply [send_query $read_sql]
      if {$optionS(debug)} {
	puts stderr "reply from remote database:$reply"
      }
      if {$reply == ""} {
	utdmsg errmsg $routine "no reply from remote database @ $optionS(host):$optionS(testport)...\n\n"
	after 5000
	exit 1
      }
      set len [llength $reply]
      if {$len == 2} {
	set status [lindex $reply 0]
	if {$status == "ERROR"} {
	  utdmsg errmsg $routine "no reply from remote database @ $optionS(host):$optionS(testport)...\n"
	  utdmsg errmsg null "[lindex $reply 1]\n\n"
	  after 5000
	  exit 1
	}
      }
      set dbS ""
      return ""
    } else {
      if {!([file exists $filename])} {
	utdmsg errmsg $routine "could not open $filename...\n\n"
	after 5000
	exit 1
      }
      set status [sqlite3 exam $filename]
      set dbS exam
      return $dbS
    }
  }

  proc close_db {database} {
    variable optionS
    if {$optionS(debug)} {
      puts stderr "closing database $database..."
    }
    $database close
  }

  proc num_items {database table_name} {
    variable optionS
    if {$optionS(testport) != ""} {
      set sql "SELECT COUNT(*) FROM $table_name;"
      set vals [send_query $sql]
    } else {
      set vals [$database eval "SELECT COUNT(*) FROM $table_name"]
    }
    return $vals
  }

  proc user_exists {database table field item} {
    variable optionS
    if {$optionS(testport) != ""} {
      set sql "SELECT * FROM $table WHERE `$field` == '$item';"
      set vals [send_query $sql]
    } else {
      set vals [$database eval "SELECT * FROM $table WHERE `$field` == '$item'"]
    }
    return $vals
  }

  proc get_user_field {database table field_name user} {
    variable optionS
    if {$optionS(testport) != ""} {
      set sql "SELECT $field_name FROM $table WHERE `Username` == '$user';"
      set vals [send_query $sql]
    } else {
      set vals [$database eval "SELECT $field_name FROM $table WHERE `Username` == '$user'"]
    }
    return $vals
  }

  proc column_info {database table} {
    variable optionS
    if {$optionS(testport) != ""} {
      set sql "PRAGMA table_info('$table');"
      set vals [send_query $sql]
    } else {
      set vals [$database eval "PRAGMA table_info('$table')"]
    }
    return $vals
  }

  proc column_exists {col_info column} {
    set num_items [llength $col_info]
    for {set item 0} {$item < $num_items} {incr item 5} {
      set col_id [lindex $col_info $item]
      incr item
      set col_name [lindex $col_info $item]
      if {$col_name == $column} {
	return true
      }
    }
    return false
  }

  proc column_add {database table field type} {
    variable optionS
    if {$optionS(testport) != ""} {
      set sql "ALTER TABLE $table ADD COLUMN $field $type;"
      while {1} {
	if {[catch {set vals [send_query $sql]} msg]} {
	  puts stderr "database busy... waiting..."
	  after 1000
	  continue
	}
	break
      }
    } else {
      while {1} {
	if {[catch {set vals [$database eval "ALTER TABLE $table ADD COLUMN $field $type"]} msg]} {
	  puts stderr "database busy... waiting..."
	  after 1000
	  continue
	}
	break
      }
    }
    return $vals
  }

  proc set_user_field_value {database table field user value} {
    variable optionS
    if {$optionS(testport) != ""} {
      set sql "UPDATE $table SET `$field` = '$value' WHERE `Username` == '$user';"
      while {1} {
	if {[catch {set vals [send_query $sql]} msg]} {
	  puts stderr "database busy... waiting..."
	  after 1000
	  continue
	}
	break
      }
    } else {
      while {1} {
	if {[catch {set vals [$database eval "UPDATE $table SET `$field` = '$value' WHERE `Username` == '$user'"]} msg]} {
	  puts stderr "database busy... waiting..."
	  after 1000
	  continue
	}
	break
      }
    }
    return $vals
  }

  proc set_field_init_value {database table field value} {
    variable optionS
    if {$optionS(testport) != ""} {
      set sql "UPDATE $table SET `$field` = '$value';"
      while {1} {
	if {[catch {set vals [send_query $sql]} msg]} {
	  puts stderr "database busy... waiting..."
	  after 1000
	  continue
	}
	break
      }
    } else {
      while {1} {
	if {[catch {set vals [$database eval "UPDATE $table SET `$field` = '$value'"]} msg]} {
	  puts stderr "database busy... waiting..."
	  after 1000
	  continue
	}
	break
      }
    }
    return $vals
  }

  proc get_test_name { } {
    variable optionS
    return $optionS(test_name)
  }

  # Map a (question, field) pair onto the column that holds it.  The column
  # names are prefixed with the test name, so the memory test and the cache
  # test can live side by side in one exam database.
  proc test_field_name {question field_type name_var type_var init_var value_var} {
    upvar $name_var full_field_name
    upvar $type_var field_type_sql
    upvar $init_var field_init
    upvar $value_var field_init_value

    set test_name [get_test_name]
    set field_init_value 0
    switch $field_type {
      "correct" {
	set full_field_name "${test_name}_${question}_stat"
	set field_type_sql INTEGER
	set field_init false
      }
      "answer" {
	set full_field_name "${test_name}_${question}_val"
	set field_type_sql TEXT
	set field_init false
      }
      "tries" {
	set full_field_name "${test_name}_${question}_try"
	set field_type_sql INTEGER
	set field_init true
	set field_init_value 0
      }
      default {
	return false
      }
    }
    return true
  }

  proc get_test_field {netid question field_type} {
    variable dbS

    if {!([test_field_name $question $field_type full_field_name field_type_sql \
	      field_init field_init_value])} {
      utdmsg errmsg "::utdmemory::get_test_field" "unknown field type: $field_type\n"
      return ""
    }
    set col_info [column_info $dbS exam]

    set exists [column_exists $col_info $full_field_name]
    if {!($exists)} {
      column_add $dbS exam $full_field_name $field_type_sql
      if {$field_init} {
	set_field_init_value $dbS exam $full_field_name $field_init_value
      } else {
	return "" ; # Nothing there
      }
    }
    # It exists so retrieve current value
    set field_info [get_user_field $dbS exam $full_field_name $netid]
    return $field_info
  }

  proc set_test_field {netid question field_type value} {
    variable dbS

    if {!([test_field_name $question $field_type full_field_name field_type_sql \
	      field_init field_init_value])} {
      utdmsg errmsg "::utdmemory::set_test_field" "unknown field type: $field_type\n"
      return ""
    }
    set col_info [column_info $dbS exam]

    set exists [column_exists $col_info $full_field_name]
    if {!($exists)} {
      column_add $dbS exam $full_field_name $field_type_sql
      if {$field_init} {
	set_field_init_value $dbS exam $full_field_name $field_init_value
      }
    }
    set_user_field_value $dbS exam $full_field_name $netid $value
  }

  # Read a per-student setup column.  Unlike the cache tool this does not
  # abort when the column is missing: the caller supplies a default so an
  # existing exam database does not have to be rebuilt to run a memory test.
  proc get_user_setup {netid field default} {
    variable dbS

    set col_info [column_info $dbS exam]
    if {!([column_exists $col_info $field])} {
      return $default
    }
    set val [get_user_field $dbS exam $field $netid]
    if {$val == ""} {
      return $default
    }
    return $val
  }

  proc test_login { } {
    variable optionS
    variable dbS
    variable netidS
    variable firstS
    variable lastS
    variable passwdS

    # First see if we can open test database
    open_db $optionS(test)

    set w .utdmemory_login

    # First make sure main dialog doesn't exist.
    if {[winfo exists $w]} {
      wm withdraw $w
      wm deiconify $w
      return $netidS ;
    }

    toplevel $w  \
      -background {lightgray} \
      -highlightbackground {lightgray}

    wm title $w {Memory Test Login}
    wm protocol $w WM_DELETE_WINDOW "exit 1"

    tixLabelFrame $w.info -label {Name} -labelside acrosstop \
      -options {
	label.padX 5
	label.padY 0
    }
    set fname [$w.info subwidget frame]

    tixComboBox $fname.first -labelside left -label "First Name:" \
      -variable ::utdmemory::firstS -selectmode immediate \
      -dropdown true -editable true -width 20 \
      -options {
	listbox.height 6
	label.width 10
	label.anchor e
      }
    tixComboBox $fname.last -labelside left -label "Last Name:" \
      -variable ::utdmemory::lastS -selectmode immediate \
      -dropdown true -editable true  -width 20 \
      -options {
	listbox.height 6
	label.width 10
	label.anchor e
      }
    tixComboBox $fname.netid -labelside left -label "Net ID:" \
      -variable ::utdmemory::netidS -selectmode immediate \
      -dropdown true -editable true  -width 20 \
      -options {
	listbox.height 6
	label.width 10
	label.anchor e
      }
    tixComboBox $fname.password -labelside left -label "Password:" \
      -variable ::utdmemory::passwdS -selectmode immediate \
      -dropdown true -editable true  -width 20 \
      -options {
	listbox.height 6
	label.width 10
	label.anchor e
      }
    set fentry [$fname.password subwidget entry]
    $fentry configure -show *

    label $fname.message -text "" -foreground red -textvariable ::utdmemory::msgS

    pack $fname.first -side top -expand yes -fill x
    pack $fname.last -side top -expand yes -fill x
    pack $fname.netid -side top -expand yes -fill x
    pack $fname.password  -side top -expand yes -fill x
    pack $fname.message  -side top -expand yes -fill x
    tixButtonBox $w.buttons -orientation horizontal
    $w.buttons add new -text "Submit" -command "::utdmemory::submit $w"

    pack $w.info -side top -fill both -expand yes
    pack $w.buttons -side top -fill x -expand yes
    tkwait window $w
    return $netidS

  }

  proc submit {w} {
    variable dbS
    variable msgS
    variable netidS
    variable firstS
    variable lastS
    variable passwdS
    variable optionS

    if {$firstS == ""} {
      set msgS "Please enter first name"
      return ;
    }
    if {$lastS == ""} {
      set msgS "Please enter last name"
      return ;
    }
    if {$netidS == ""} {
      set msgS "Please enter net id"
      return ;
    }
    if {$passwdS == ""} {
      set msgS "Please enter password"
      return ;
    }
    set user_info [user_exists $dbS exam Username $netidS]
    if {$optionS(debug)} {
      puts stderr "DEBUG:user found: $user_info\n"
    }
    if {$user_info == ""} {
      set msgS "Username $netidS not found.  Netid is lower case"
      return ;
    }
    set passwd_info [get_user_field $dbS exam Password $netidS]
    if {$passwd_info == ""} {
      set msgS "Username ${netidS}'s password not found. Please report."
      return ;
    }
    if {$passwdS != $passwd_info} {
      set msgS "Username ${netidS}'s passwords do not match."
      return ;
    }
    destroy $w
  }

  proc get_user_data {netid field} {
    variable dbS
    set info [get_user_field $dbS exam $field $netid]
  }

}
