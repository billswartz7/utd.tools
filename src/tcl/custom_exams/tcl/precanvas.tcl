#
# $Id$
# $Log$
#

namespace eval utd {

  variable fieldS 

  proc chose_fields {fields csv_line} {
    variable fieldS 

    set len [llength $csv_line]
    foreach defined_field $fields {
      for {set i 0} {$i < $len} {incr i} {
	set f [lindex $csv_line $i]
	set cval [string compare $f $defined_field]
	if {$cval == 0} {
	  set fieldS($f) $i
	}
      }
    }
  }


  proc convert_csv { filename fields args } {
    variable fieldS 
    package require csv

    set debug_flag 1
    set routine "utd::convert_csv"
    utdmsg imsg $routine "Welcome to the Canvas -> .csv translator\n\n"

    if {$filename == ""} {
      utdmsg errmsg $routine "No file name specified.\n"
      return ;
    }
    set f [open $filename "r"]
    if {$f == ""} {
      utdmsg errmsg $routine "Could not open file:$filename\n"
      exit 1 ;
    }
    set file_data [read $f]
    close $f
    set rootname [file rootname $filename]


    # Break data into lines
    set lines [split $file_data "\r\n"]
    if {$debug_flag} {
      set cnt 0
      foreach line $lines {
	incr cnt
	puts stderr "line($cnt): $line"
      }
    }

    # variables to control parsing
    set first_line [lindex $lines 0]
    set parsed_line [::csv::split $first_line]
    set len [llength $parsed_line]
    if {$debug_flag} {
      puts "first line len:$len parsed_line: $parsed_line"
    }
    chose_fields $fields $parsed_line

    if {$debug_flag} {
      puts stderr "array: [array get fieldS]"
    }

    set out_file ${rootname}.csv
    set fout [open $out_file "w"]
    if {$fout == ""} {
      utdmsg errmsg $routine "Cannot open $out_file for writing.\n"
      return ;
    }


    # Now process the file
    set lcount 0
    set last bogus
    set first_line ""
    set first fbogus
    set items [array names fieldS]
    foreach line $lines {
      incr lcount
      if {$lcount == 1} {
	set first_line $line
	continue  ;
      } elseif {$lcount == 2} {
	set new_line "\"Last Name\",\"First Name\",Username,"
	append new_line $first_line
	append new_line $line
	puts $fout "$new_line"
	continue  ;
      }
      set parsed_line [::csv::split $line]
      if {$parsed_line != ""} {
	foreach item $fields {
	  set idx $fieldS($item)
	  if {$item == "Student"} {
	    set csv_val [lindex $parsed_line $idx]
	    set name_fields [split $csv_val ,]
	    set last [lindex $name_fields 0]
	    set first [lindex $name_fields 1]
	    set first [string range $first 1 end]
	    puts stderr "student $item idx:$idx val:$csv_val f:$first l:$last"

	  } elseif {$item == "SIS Login ID"} {
	    set csv_val [lindex $parsed_line $idx]
	    set netname_fields [split $csv_val @]
	    set netid [lindex $netname_fields 0]
	    puts stderr "Netid $item idx:$idx val:$csv_val netid:$netid"
	    puts $fout "\"${last}\",\"${first}\",\"${netid}\",$line"
	  }
	}
      }
    }
    close $fout
  }
}

# wm withdraw .
# define the fields
lappend fields {Student}
lappend fields {SIS Login ID}

expr {srand(3)}
set filename ""
set vars_filename ""
global argv
set args $argv
set args [utdscript_args]
set args [string trimright $args]
puts stderr "argv:$argv"
set num_args [llength $args]
for {set i 0} {$i < $num_args} {incr i} {
  set arg_el [lindex $args $i]
  if {$arg_el == "debug" } {
    set debug_flag on
    puts stdout "debug mode enabled.\n"
    flush stdout
  } elseif {$arg_el == "help" } {
    utdmsg imsg null "Usage:\n"
    utdmsg imsg null "  precanvas <CSVfilename>\n\n"
    exit 0
  } elseif {$filename == ""} {
    set filename $arg_el
  } else {
    set vars_filename $arg_el
  }
}
utd::convert_csv $filename $fields

utdexit
