set -e
SRC=../in/lecture.mp4
# V1: 얼굴 화면(움직이는 그림) + 회색 배경의 다른 화면 크기 + 키프레임 간격 10초(긴 GOP)
ffmpeg -v error -y -i $SRC -f lavfi -i "testsrc2=size=200x150:rate=15" -filter_complex \
 "[0:v]crop=1440:1080:144:0,scale=960:720[s];[s]pad=1280:800:240:40:color=0x3a3f44[p];[p][1:v]overlay=1040:610:shortest=1,fps=15[v]" \
 -map "[v]" -map 0:a -c:v libx264 -preset veryfast -crf 30 -g 150 -keyint_min 150 -sc_threshold 0 -c:a copy v1_facecam.mp4
# V2: 앞 슬라이드로 되돌아가기 (1,2,3, 다시 2, 4,5,6,7) + 서서히 바뀌는 전환(크로스페이드 1초)
ffmpeg -v error -y -i $SRC -filter_complex \
 "[0:v]crop=1440:1080:144:0,scale=960:720,fps=15,split=3[a][b][c];\
  [a]trim=0:190,setpts=PTS-STARTPTS[p1];[b]trim=150:162,setpts=PTS-STARTPTS[p2];[c]trim=190:447,setpts=PTS-STARTPTS[p3];\
  [p1][p2]xfade=transition=fade:duration=1:offset=189[x1];[x1][p3]xfade=transition=fade:duration=1:offset=200[v]" \
 -map "[v]" -an -c:v libx264 -preset veryfast -crf 30 v2_revisit.mp4
# V3: 긴 강의 (원본 4번 이어붙이기, 재인코딩 없음 ≈ 30분)
printf "file '%s'\n" $SRC $SRC $SRC $SRC > list.txt
ffmpeg -v error -y -f concat -safe 0 -i list.txt -c copy v3_long.mp4
echo done
